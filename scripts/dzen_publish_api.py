#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация черновиков Дзена через editor API + защита от капчи и очередь по слотам.

Метод публикации (найден в бандле article-editor-desktop):
    POST /editor-api/v2/update-publication-content-and-publish?publisherId=<канал>
    заголовок x-csrf-token, fp = JSON.stringify(await window.Greed.get())
    тело: {id, preview, snippetFrozen, hasNativeAds, commentsFlagState,
           delayedPublicationFlagState, requestedPublishTime?, visibleComments,
           visibilityType, premiumTariffs, customCommentsTitle, articleContent,
           maxCrosspostingSelected, tagsInput:{tags,detectedTagsShown}, darkPost,
           pixelsUpdate, fp}

Капча (VK SmartCaptcha) НЕ обходится. При любом признаке капчи скрипт:
    1) делает скриншот экрана публикации в shots/,
    2) отправляет владельцу в Telegram sendPhoto через прокси,
    3) пишет dzen-manual/captcha_state.json = «ждёт подтверждения»,
    4) НЕ падает и НЕ продолжает публикацию — ждёт ручного подтверждения.

Команды:
    python scripts/dzen_publish_api.py check
        RustDesk (служба Running + процесс) и состояние капчи.

    python scripts/dzen_publish_api.py dry-run [--limit N]
        Сухой прогон: проверки очереди, сколько материалов готовы, план по слотам.

    python scripts/dzen_publish_api.py publish [--slot HH:MM] [--force] [--dry-run]
        Один материал в текущий слот 09:00/13:00/18:00/22:00 (МСК).
        Вне окна слота ничего не публикует и печатает ближайший слот.

    python scripts/dzen_publish_api.py resume [--pubid ID] [--wait]
        Повторный захват после капчи: заново открывает экран публикации,
        получает СВЕЖУЮ капчу (старая недействительна), отправляет новое
        уведомление и снова встаёт в «ждёт подтверждения». Без таймаута.
        --wait — после подтверждения владельцем дождаться завершения.

    python scripts/dzen_publish_api.py watch
        Следить за экраном капчи без таймаута: как только владелец подтвердил
        капчу и материал опубликовался — уведомление об успехе.

    python scripts/dzen_publish_api.py one <pubid> [--tags "a,b,c"] [--delay ISO]
    python scripts/dzen_publish_api.py queue [N]      (ручной режим, слоты не соблюдает)
    python scripts/dzen_publish_api.py preview <pubid>
    python scripts/dzen_publish_api.py status <pubid>
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
import os
import re
import subprocess
import sys
import random
import time
import traceback
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402
import tg_report  # noqa: E402

# --- константы проекта -------------------------------------------------------
CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"
PUBLIST = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"
DRAFTS_PAGE = PUBLIST + "?state=draft"
EDITOR_URL = "https://dzen.ru/profile/editor/id/%s/%s/edit" % (CHANNEL_ID, "%s")
COVER_BASE = "https://ponjatno-pro.ru/static/covers/"

MAN = ROOT / "dzen-manual"
QUEUE = MAN / "queue.json"
DRAFTS = MAN / "drafts.json"
PUBLISHED = MAN / "published.json"
REWORK = MAN / "rework.json"
CATALOG = MAN / "catalog.json"
CAPTCHA_STATE = MAN / "captcha_state.json"
SLOTS_STATE = MAN / "slots.json"
LIVE_CACHE = MAN / "published_live.json"
REMOTE_STATE = MAN / "remote_state.json"
COVERS = ROOT / "static" / "covers"
SHOTS = ROOT / "shots"
LOGS = ROOT / "logs"
LOG_FILE = LOGS / "publish.log"

PUBLISH_PATH = "/editor-api/v2/update-publication-content-and-publish"
GET_PUB = "/editor-api/v2/publisher/%s/publication/%s" % (CHANNEL_ID, "%s")
LIST_PATH = ("/editor-api/v3/publications?state=published&pageSize=100"
             "&publisherId=%s&view=list" % CHANNEL_ID)

MSK = dt.timezone(dt.timedelta(hours=3))
TREND_SLOTS = ("10:00", "20:00")   # в эти слоты первым берётся трендовый материал

PUBLISH_MODE_FILE = MAN / "publish_mode.txt"


def publish_mode() -> str:
    """Режим выпуска: 'ui' — ручной через интерфейс Студии (клики), 'api' — POST API."""
    try:
        m = PUBLISH_MODE_FILE.read_text(encoding="utf-8").strip().lower()
        if m in ("ui", "api"):
            return m
    except Exception:
        pass
    return "ui"


def trend_slugs() -> set:
    """Slug тем с тегом trend из content-plan.json."""
    try:
        plan = load_json(ROOT / "content-plan.json", {})
        return {t.get("slug") for t in (plan.get("topics") or []) if t.get("tag") == "trend"}
    except Exception:
        return set()


def is_trend_row(row: dict) -> bool:
    return str(row.get("slug") or "") in trend_slugs()

SLOT_TIMES = tuple(dt.time(h, 0) for h in (8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 20, 22))
SLOT_LABELS = ("08:00", "09:00", "10:00", "11:00", "12:00", "14:00", "15:00", "16:00", "17:00", "18:00", "20:00", "22:00")  # 12 слотов: 10 обычных + 2 трендовых
SLOT_WINDOW_MIN = 120          # окно догоняющей публикации после начала слота
MIN_TEXT_CHARS = 400           # правило: текст не короче 400 знаков

# --- отбор материалов в очередь публикации ----------------------------------
# Строка очереди попадает в публикацию ТОЛЬКО если её статус не входит ни в
# DONE_STATUSES, ни в DEAD_STATUSES. Раньше здесь проверялся один
# "published" — поэтому удалённый из Дзена материал (status="deleted") снова и
# снова выбирался на публикацию, GET публикации отдавал 404, слот падал в
# "error", и цикл повторялся с тем же pubid.
DONE_STATUSES = frozenset({"published", "done"})
DEAD_STATUSES = frozenset({
    "deleted", "delete", "removed", "trashed", "archived", "banned",
    "skip", "skipped", "waiting_captcha", "waiting_confirmation",
    "scheduled", "publishing", "rework",
})

# причины, по которым строка уже не кандидат на публикацию
R_PUBLISHED = "already_published"
R_DELETED = "deleted_in_dzen"
R_REWORK = "rework"
R_NO_PUBID = "no_pubid"
R_STATUS = "status:"          # + статус строки

RUSTDESK_ID = "328 608 845"
RUSTDESK_PASSWORD = "Ponjatno2026"
RUSTDESK_EXE = r"F:\RustDesk\rustdesk.exe"
RUSTDESK_URL = "https://rustdesk.com/"
REMOTE_ALERT_COOLDOWN_MIN = 30

WAITING = "waiting_confirmation"
WAITING_RU = "ждёт подтверждения"
CLEAR = "clear"

# цифры, которые требуют источника (как в scripts/dzen_factcheck_all.py)
NUMBER_RISK = re.compile(
    r"\d[\d\s.,]*\s*(?:%|процент|млрд|млн|тыс|₸|\$|доллар|руб|\bшт\b|предзаказ|"
    r"реценз|обзор|мисси|код)")
# источники: явные ссылки и упоминания доменов в тексте черновика
SOURCE_HINT = re.compile(r"https?://[^\s)»]+|\b[a-z0-9-]+\.(?:ru|com|org|net|io|uz|kz|by)\b", re.I)
# редакционный красный флаг (scripts/quality_check.py)
FOREIGN_MARKERS = ("тенге", "₸", "казахстан", "беларус", "гривн", "злот", "рупий", "лари", "kzt")

FETCH_JS = """(async () => {
  const r = await fetch(%s, {method: %s, credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken, 'content-type': 'application/json'},
    body: %s});
  const t = await r.text();
  // Список публикаций v3 уже превышает 400 тыс. символов; обрезанный JSON
  // молча превращал живой список в устаревший кеш.
  return JSON.stringify({status: r.status, body: t.slice(0, 5000000)});
})()"""

CAPTCHA_PROBE_JS = r"""(() => {
  try {
    const body = (document.body && document.body.innerText) || '';
    const low = body.toLowerCase();
    const visible = (e) => {
      const r = e.getBoundingClientRect();
      const cs = getComputedStyle(e);
      return r.width > 50 && r.height > 30 && cs.visibility !== 'hidden'
        && cs.display !== 'none' && cs.opacity !== '0';
    };
    const boxes = [...document.querySelectorAll(
      '[role=dialog],[class*=modal],[class*=Modal],[class*=overlay],[class*=Overlay]')]
      .filter(e => { const r = e.getBoundingClientRect(); return r.width > 200 && r.height > 80; });
    const dlg = boxes.map(e => (e.innerText || '').trim()).join(' ');
    const iframes = [...document.querySelectorAll('iframe')]
      .filter(f => visible(f))
      .map(f => f.src || '').filter(s => /vk|smartcaptcha|captcha|not_robot/i.test(s));
    const nodes = [...document.querySelectorAll(
      '[class*=captcha],[class*=Captcha],[id*=captcha],[data-testid*=captcha]')]
      .filter(visible).length;
    const signals = [];
    const robot = (low.indexOf('не робот') >= 0 || dlg.toLowerCase().indexOf('не робот') >= 0);
    if (robot) signals.push('фраза «... не робот»');
    else if (dlg.toLowerCase().indexOf('подтвердите') >= 0
             && dlg.toLowerCase().indexOf('робот') >= 0) signals.push('фраза «Подтвердите...»');
    if (iframes.length) signals.push('iframe SmartCaptcha');
    if (nodes > 0) signals.push('видимый элемент капчи');
    if (/not_robot_captcha/i.test(location.href)) signals.push('URL капчи');
    return JSON.stringify({url: location.href, signals: signals,
      iframes: iframes.slice(0, 5), captcha_nodes: nodes,
      dialogs: boxes.map(e => (e.innerText || '').trim().slice(0, 300)).slice(0, 5),
      title: document.title});
  } catch (e) {
    return JSON.stringify({url: location.href, signals: [], error: String(e)});
  }
})()"""


# --- журнал и мелкие утилиты -------------------------------------------------
def log(message: str) -> None:
    stamp = dt.datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S")
    line = "[%s] %s" % (stamp, message)
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        print(message.encode("utf-8", "replace").decode("utf-8", "replace"), flush=True)
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def iso_now() -> str:
    return dt.datetime.now(MSK).isoformat(timespec="seconds")


def now_msk() -> dt.datetime:
    return dt.datetime.now(MSK)


def load_json(path: Path, default):
    try:
        if path.exists():
            # utf-8-sig читает и файлы с BOM, и обычный UTF-8
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        log("не прочитать %s: %s" % (path, exc))
    return default


def atomic_write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False) + "\n")
    except Exception as exc:
        log("не записался аудит %s: %s" % (path.name, exc))


def escape_html(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --- вкладка Chrome и вызовы API --------------------------------------------
def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    if not pages:
        raise SystemExit("нет открытых вкладок Chrome с --remote-debugging-port=9222")

    def score(t):
        u = t.get("url") or ""
        if "dzen.ru/profile/editor" in u:
            return 0
        if "dzen.ru" in u:
            return 1
        return 9 if u.startswith("about:") else 5

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def tab_url(t: cdp.Tab) -> str:
    try:
        return str(t.js("location.href") or "")
    except Exception:
        return ""


def ensure_origin(t: cdp.Tab) -> None:
    """fetch к /editor-api работает только со страницы студии Dzen.

    Главная dzen.ru и страницы статей тоже живут на dzen.ru, но там нет
    window._csrfToken — запрос уходит без токена и API отвечает ошибкой.
    Поэтому проверяем и путь, и сам токен.
    """
    url = tab_url(t)
    on_studio = url.startswith("https://dzen.ru/profile/editor")
    if on_studio and t.wait_js("!!window._csrfToken", timeout=3):
        return
    t.goto(PUBLIST, wait=5)
    if not t.wait_js("!!window._csrfToken", timeout=20):
        where = tab_url(t)
        log("внимание: window._csrfToken не появился на странице студии (%s)" % where)
        if "passport.yandex" in where or "auth" in where:
            auth_alert(where)


def auth_alert(where: str) -> None:
    """Сессия Дзена истекла — один раз сообщаем владельцу."""
    stamp = MAN / "auth_alert.json"
    data = load_json(stamp, {})
    now = time.time()
    if now - float(data.get("at", 0)) < 3600:
        return
    atomic_write_json(stamp, {"at": now})
    notify("\n".join([
        "🔐 Сессия Дзена истекла",
        "Браузер уводит на страницу входа, поэтому публикации не идут.",
        "Адрес: " + where,
        "Войдите в аккаунт в окне Chrome (можно через RustDesk: ID 328 608 845, пароль Ponjatno2026).",
        "После входа публикации возобновятся сами.",
    ]))


def api(t: cdp.Tab, method: str, path: str, body=None) -> dict:
    try:
        raw = t.js(FETCH_JS % (json.dumps(path), json.dumps(method),
                               json.dumps(json.dumps(body, ensure_ascii=False))
                               if body is not None else "null"))
    except Exception as exc:
        return {"status": 0, "body": "", "error": str(exc)}
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {"status": 0, "body": str(raw)[:300]}
    except Exception:
        return {"status": 0, "body": str(raw)[:300]}


# --- капча -------------------------------------------------------------------
def detect_captcha(t: cdp.Tab) -> dict:
    """Признаки капчи в DOM: диалог «не робот»/«Подтвердите», iframe, узлы капчи."""
    try:
        raw = t.js(CAPTCHA_PROBE_JS)
        st = json.loads(raw or "{}")
    except Exception as exc:
        return {"captcha": False, "signals": [], "error": str(exc)}
    signals = [s for s in (st.get("signals") or []) if s]
    return {"captcha": bool(signals), "signals": signals,
            "url": st.get("url") or "", "dialogs": st.get("dialogs") or [],
            "iframes": st.get("iframes") or []}


def is_captcha_api_response(res: dict | None) -> bool:
    """Ошибка captcha-required-error в ответе API."""
    if not res:
        return False
    low = str(res.get("body") or "").lower()
    if "captcha-required-error" in low:
        return True
    if "not_robot_captcha" in low:
        return True
    if "captcha" in low and ("id.vk" in low or "captchalink" in low):
        return True
    return False


def captcha_link_from_response(res: dict | None) -> str:
    if not res:
        return ""
    try:
        data = json.loads(res.get("body") or "{}")
    except Exception:
        return ""
    link = data.get("captchaLink") or ""
    if not link:
        for err in data.get("errors") or []:
            if isinstance(err, dict) and err.get("captchaLink"):
                link = err["captchaLink"]
                break
    return str(link)


def load_captcha_state() -> dict:
    data = load_json(CAPTCHA_STATE, {})
    return data if isinstance(data, dict) else {}


def captcha_waiting() -> bool:
    return load_captcha_state().get("state") == WAITING


def write_captcha_state(**fields) -> dict:
    prev = load_captcha_state()
    now = iso_now()
    same_episode = (prev.get("state") == WAITING
                    and prev.get("pubid") == fields.get("pubid")
                    and prev.get("resume_count") == fields.get("resume_count",
                                                              prev.get("resume_count")))
    data = {"state": WAITING, "state_ru": WAITING_RU,
            "since": prev.get("since") if same_episode and prev.get("since") else now}
    if prev.get("resume_count") and "resume_count" not in fields:
        data["resume_count"] = prev["resume_count"]
    data.update({k: v for k, v in fields.items() if v is not None})
    data["last_captcha_at"] = now
    data["updated_at"] = now
    atomic_write_json(CAPTCHA_STATE, data)
    return data


def clear_captcha_state(reason: str) -> None:
    prev = load_captcha_state()
    data = {"state": CLEAR, "state_ru": "нет ожидания",
            "cleared_at": iso_now(), "reason": reason}
    if prev.get("last_captcha_at"):
        data["last_captcha_at"] = prev["last_captcha_at"]
    atomic_write_json(CAPTCHA_STATE, data)


CAPTCHA_COOLDOWN_MIN = 60  # пауза после эпизода капчи: Дзен не трогаем 1 час


def captcha_cooldown_left() -> float:
    """Сколько минут ещё действует пауза после последней капчи."""
    st = load_captcha_state()
    la = st.get("last_captcha_at")
    if not la:
        return 0.0
    try:
        when = dt.datetime.fromisoformat(la)
        now = dt.datetime.now(when.tzinfo) if when.tzinfo else dt.datetime.now()
        mins = (now - when).total_seconds() / 60.0
    except Exception:
        return 0.0
    return max(0.0, CAPTCHA_COOLDOWN_MIN - mins)


# --- Telegram ----------------------------------------------------------------
def notify(text: str, photo: str | None = None) -> bool:
    """Отправка владельцу. Сбой Telegram не роняет публикацию."""
    env = tg_report.load_env()
    token, chat = env.get("TG_BOT_TOKEN"), env.get("TG_CHAT_ID")
    audit = {"at": iso_now(), "photo": photo or "", "text": text}
    if not token or not chat:
        log("Telegram: нет TG_BOT_TOKEN/TG_CHAT_ID — уведомление не отправлено")
        audit["ok"] = False
        append_jsonl(LOGS / "telegram.jsonl", audit)
        return False
    log("Telegram: отправляю (%s)" % ("фото+текст" if photo else "текст"))
    ok = False
    if photo and Path(photo).exists():
        try:
            tg_report.send_photo(str(photo), text[:950], token, chat)
            log("Telegram: фото+текст отправлены")
            ok = True
        except BaseException as exc:  # SystemExit внутри tg_report
            log("Telegram: фото не ушло (%s) — пробую текстом" % str(exc)[:200])
    if not ok:
        try:
            tg_report.send(text, token, chat)
            log("Telegram: текст отправлен")
            ok = True
        except BaseException as exc:
            log("Telegram: ошибка отправки: %s" % str(exc)[:300])
    audit["ok"] = ok
    append_jsonl(LOGS / "telegram.jsonl", audit)
    return ok


def rustdesk_block() -> str:
    return ("🔗 RustDesk: %s\nID <b>%s</b> · пароль <b>%s</b>\n"
            "локально: <code>%s</code>" % (RUSTDESK_URL, RUSTDESK_ID,
                                            RUSTDESK_PASSWORD, RUSTDESK_EXE))


def notify_remote_down(info: dict) -> bool:
    prev = load_json(REMOTE_STATE, {})
    last = prev.get("alert_at") if isinstance(prev, dict) else None
    if last:
        try:
            last_dt = dt.datetime.fromisoformat(last)
            if (now_msk() - last_dt) < dt.timedelta(minutes=REMOTE_ALERT_COOLDOWN_MIN):
                log("RustDesk: уведомление недавно отправлено — не дублирую")
                return False
        except Exception:
            pass
    text = ("⚠️ <b>Удалённый доступ не работает</b>\n\n"
            "Публикация остановлена: без RustDesk владелец не сможет подтвердить капчу.\n"
            "Служба RustDesk: <b>%s</b> · процессов rustdesk: <b>%s</b>\n\n%s\n\n"
            "Проверьте службу: <code>Get-Service RustDesk</code>\n"
            "Запуск: <code>Start-Service RustDesk</code>")
    text = text % (info.get("service") or "неизвестно",
                   info.get("processes", 0), rustdesk_block())
    sent = notify(text)
    atomic_write_json(REMOTE_STATE, {"ok": False, "checked_at": iso_now(),
                                     "alert_at": iso_now(), "info": info})
    return sent


def captcha_message(row: dict, signals: list[str]) -> str:
    title = escape_html(row.get("title") or row.get("pubid") or "")
    sig = ", ".join(escape_html(s) for s in signals[:4]) or "обнаружена"
    return ("⛔ <b>Требуется подтверждение капчи</b>\n\n"
            "Материал: «%s»\n"
            "Публикация остановлена — ничего не отправлено.\n\n"
            "Экран публикации открыт в Chrome. Подключитесь по RustDesk "
            "и нажмите «Я не робот» — капчу обходим только вручную.\n\n"
            "%s\n\n"
            "Сигнал: %s\n"
            "После подтверждения: <code>python scripts\\dzen_publish_api.py resume</code>\n"
            "Статус: %s (<code>dzen-manual\\captcha_state.json</code>)") % (
        title, rustdesk_block(), sig, WAITING_RU)


def captcha_on_screen() -> bool:
    """Капча действительно видна в браузере (iframe SmartCaptcha)."""
    try:
        pages = [x for x in cdp.tabs() if x.get("type") == "page" and "dzen.ru" in (x.get("url") or "")]
        for page in pages:
            tab = cdp.Tab(page["webSocketDebuggerUrl"])
            try:
                found = tab.js("[...document.querySelectorAll('iframe')]"
                               ".some(f => f.src && f.src.includes('captcha'))")
            finally:
                try:
                    tab.ws.close()
                except Exception:
                    pass
            if found:
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def notify_captcha(row: dict, screenshot: Path | None, link: str,
                   signals: list[str]) -> bool:
    # не уведомляем, если капчи на экране нет
    if not captcha_on_screen():
        print("капча: на экране её нет — уведомление не отправляю")
        return False

    # анти-спам: про один и тот же материал — одно уведомление, пока не подтвердят
    pubid = str(row.get("pubid") or row.get("id") or "")
    stamp_file = MAN / "captcha_notify.json"
    try:
        stamps = json.loads(stamp_file.read_text(encoding="utf-8")) if stamp_file.exists() else {}
    except Exception:  # noqa: BLE001
        stamps = {}
    now = time.time()
    if pubid and now - float(stamps.get(pubid, 0)) < 86400:
        print("капча: уведомление по %s уже отправлено недавно — не спамим" % pubid[:8])
        return False
    stamps[pubid] = now
    try:
        atomic_write_json(stamp_file, stamps)
    except Exception:  # noqa: BLE001
        pass

    text = captcha_message(row, signals)
    sent = notify(text, str(screenshot) if screenshot else None)
    if link:
        tail = ("Ссылка на капчу (живёт несколько минут, откроется только в вашем Chrome):\n"
                + link)
        notify(tail[:4000])
    return sent


# --- RustDesk ----------------------------------------------------------------
PS_RUSTDESK = r"""
$ErrorActionPreference = 'SilentlyContinue'
$svc = Get-Service -Name '__SERVICE__'
$procs = @(Get-Process -Name rustdesk)
[pscustomobject]@{
  service   = if ($svc) { [string]$svc.Status } else { 'missing' }
  startType = if ($svc) { [string]$svc.StartType } else { '' }
  processes = $procs.Count
  exe       = [bool](Test-Path 'F:\RustDesk\rustdesk.exe')
} | ConvertTo-Json -Compress
"""


def run_ps(script: str, timeout: int = 30) -> tuple[str, str]:
    last = ""
    for exe in ("powershell.exe", "pwsh.exe"):
        try:
            proc = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
        except FileNotFoundError:
            last = "%s не найден" % exe
            continue
        except Exception as exc:
            last = "%s: %s" % (exe, exc)
            continue
        out = (proc.stdout or "").strip()
        if out:
            return out, (proc.stderr or "").strip()
        last = (proc.stderr or "").strip() or "пустой ответ"
    return "", last


def check_rustdesk(service_name: str = "RustDesk") -> dict:
    """Служба RustDesk Running + существует процесс rustdesk.exe."""
    script = PS_RUSTDESK.replace("__SERVICE__", service_name)
    out, err = run_ps(script)
    info: dict = {}
    if out:
        try:
            info = json.loads(out.splitlines()[-1])
        except Exception:
            info = {}
    if not info:
        sc_out, sc_err = run_ps("sc.exe query " + service_name)
        status = "unknown"
        m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", sc_out or "")
        if m:
            status = m.group(1)
        info = {"service": status, "processes": 0, "exe": False,
                "error": err or sc_err or "не удалось прочитать состояние"}
    service = str(info.get("service") or "")
    processes = int(info.get("processes") or 0)
    service_running = service.lower() in ("running", "4")
    process_running = processes > 0
    result = {
        "ok": bool(service_running and process_running),
        "service": service,
        "startType": info.get("startType") or "",
        "processes": processes,
        "exe": bool(info.get("exe")),
        "service_running": service_running,
        "process_running": process_running,
        "checked_at": iso_now(),
    }
    if info.get("error"):
        result["error"] = info["error"]
    return result


def rustdesk_summary(rd: dict) -> str:
    state = "ок" if rd.get("ok") else "ПРОБЛЕМА"
    return ("RustDesk: %s — служба %s, процессов rustdesk.exe %d, exe %s"
            % (state, rd.get("service"), rd.get("processes", 0),
               "есть" if rd.get("exe") else "нет"))


# --- очередь, черновики, опубликованное --------------------------------------
def load_queue() -> list[dict]:
    data = load_json(QUEUE, [])
    return data if isinstance(data, list) else []


def save_queue(rows: list[dict]) -> None:
    atomic_write_json(QUEUE, rows)


def load_drafts() -> dict[str, dict]:
    data = load_json(DRAFTS, [])
    return {d["pubid"]: d for d in data if isinstance(d, dict) and d.get("pubid")}


def find_row(pubid: str) -> dict | None:
    for row in load_queue():
        if row.get("pubid") == pubid:
            return row
    return None


def load_published() -> dict:
    data = load_json(PUBLISHED, {})
    if isinstance(data, dict):
        # служебные ключи ("_deleted", "_comment") — не публикации
        return {k: v for k, v in data.items() if not str(k).startswith("_")}
    if isinstance(data, list):
        return {str(e.get("pubid")): e for e in data if isinstance(e, dict) and e.get("pubid")}
    return {}


def published_deleted() -> dict[str, dict]:
    """Материалы, удалённые из Дзена: published.json -> "_deleted".

    Владелец удаляет материалы из студии (например, ушедшие в ленту без
    обложки). Такой pubid нельзя публиковать повторно — иначе цикл вечно
    возвращается к мёртвому черновику.
    """
    data = load_json(PUBLISHED, {})
    out: dict[str, dict] = {}
    if isinstance(data, dict):
        for key in ("_deleted", "deleted"):
            block = data.get(key)
            if isinstance(block, dict):
                for pubid, info in block.items():
                    out[str(pubid)] = info if isinstance(info, dict) else {}
            elif isinstance(block, list):
                for info in block:
                    if isinstance(info, dict) and info.get("pubid"):
                        out[str(info["pubid"])] = info
    return out


def load_rework() -> list[dict]:
    data = load_json(REWORK, [])
    return data if isinstance(data, list) else []


def rework_ids() -> set[str]:
    return {str(e.get("pubid")) for e in load_rework() if isinstance(e, dict) and e.get("pubid")}


def clear_rework(pubid: str) -> int:
    """Убрать записи о сбое после успешного восстановления того же черновика."""
    if not pubid:
        return 0
    data = load_rework()
    kept = [e for e in data if not (isinstance(e, dict) and str(e.get("pubid")) == pubid)]
    removed = len(data) - len(kept)
    if removed:
        atomic_write_json(REWORK, kept)
    return removed


def row_status(row: dict) -> str:
    """Статус строки очереди в нижнем регистре (deleted/skip/published/...)."""
    return str((row or {}).get("status") or "").strip().lower()


def skip_reason(row: dict, published: dict | None = None, rework: set[str] | None = None,
                deleted: dict | None = None, retry_rework: bool = False) -> str | None:
    """Почему строку НЕЛЬЗЯ ставить в очередь публикации. None = можно.

    Здесь и только здесь решается судьба строки: удалённые из Дзена,
    помеченные skip, уже опубликованные и ждущие капчи материалы отсекаются
    до всех проверок контента.
    """
    row = row or {}
    pubid = str(row.get("pubid") or "")
    if not pubid:
        return R_NO_PUBID
    published = load_published() if published is None else published
    rework = rework_ids() if rework is None else rework
    deleted = published_deleted() if deleted is None else deleted
    status = row_status(row)

    if status in DONE_STATUSES or pubid in published:
        return R_PUBLISHED
    if status in DEAD_STATUSES:
        return R_STATUS + status
    if pubid in deleted:
        return R_DELETED
    if pubid in rework and not retry_rework:
        return R_REWORK
    return None


def reason_text(reason: str) -> str:
    """Человеческая причина из skip_reason (для отчётов и dry-run)."""
    if reason == R_PUBLISHED:
        return "уже опубликован"
    if reason == R_DELETED:
        return "удалён из Дзена (published.json → _deleted)"
    if reason == R_REWORK:
        return "на доработке (rework.json)"
    if reason == R_NO_PUBID:
        return "в строке нет pubid"
    if reason.startswith(R_STATUS):
        return "статус очереди «%s» — материал не публикуется" % reason[len(R_STATUS):]
    return reason


def build_ready(rows: list[dict], live: list[dict], drafts: dict[str, dict],
                published: dict | None = None, rework: set[str] | None = None,
                deleted: dict | None = None,
                retry_rework: bool = False) -> dict:
    """Единственная функция, которая строит список готовых к публикации.

    Возвращает:
        ready   — можно публиковать (отсортировано по приоритету);
        blocked — прошло отбор по статусу, но не прошло проверки контента
                  (текст/обложка/дубль/цифры) — такие уходят в rework.json;
        skipped — отсеяно по статусу/удалению/капче: НЕ публиковать и НЕ
                  отправлять в rework.json (это не «доработка», а «нельзя»);
        done    — уже опубликовано.
    """
    published = load_published() if published is None else published
    rework = rework_ids() if rework is None else rework
    deleted = published_deleted() if deleted is None else deleted
    ready: list[dict] = []
    blocked: list[tuple[dict, list[str]]] = []
    skipped: list[tuple[dict, str]] = []
    done: list[dict] = []
    for row in sorted(rows or [], key=lambda r: (r.get("priority", 9),
                                                 r.get("title") or "")):
        reason = skip_reason(row, published, rework, deleted, retry_rework)
        if reason == R_PUBLISHED:
            done.append(row)
            continue
        if reason:
            skipped.append((row, reason))
            continue
        problems = check_item(row, live, drafts, published=published, deleted=deleted)
        if problems:
            blocked.append((row, problems))
        else:
            ready.append(row)
    return {"ready": ready, "blocked": blocked, "skipped": skipped, "done": done}


def record_rework(row: dict, problems: list[str], source: str = "publish") -> dict:
    data = load_rework()
    entry = next((e for e in data if isinstance(e, dict)
                  and e.get("pubid") == row.get("pubid")), None)
    fields = {
        "pubid": row.get("pubid"),
        "title": row.get("title"),
        "slug": row.get("slug"),
        "article": row.get("article"),
        "cover_file": row.get("cover"),
        "problems": problems,
        "checked_at": iso_now(),
        "source": source,
    }
    if entry is None:
        entry = dict(fields, status="rework")
        data.append(entry)
    else:
        entry.update(fields)
        entry["status"] = "rework"
    atomic_write_json(REWORK, data)
    return entry


def merge_published(data, entry: dict) -> dict | list:
    """Дописывает материал, не затирая чужие поля published.json."""
    pubid = str(entry.get("pubid"))
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and str(item.get("pubid")) == pubid:
                item.update(entry)
                return data
        data.append(entry)
        return data
    if isinstance(data, dict):
        prev = data.get(pubid)
        merged = dict(prev) if isinstance(prev, dict) else {}
        merged.update(entry)
        data[pubid] = merged
        return data
    return {pubid: entry}


def record_published(row: dict, url: str, screenshot: Path | None, slot: str = "",
                     tags: list[str] | None = None, extra: dict | None = None) -> dict:
    entry = {
        "pubid": row.get("pubid"),
        "title": row.get("title"),
        "slug": row.get("slug"),
        "article": row.get("article"),
        "url": url,
        "published_at": iso_now(),
        "slot": slot,
        "tags": tags or [],
        "chars": row.get("chars"),
        "status": "published",
        "channel_id": CHANNEL_ID,
        "screenshot": str(screenshot.relative_to(ROOT)) if screenshot else "",
    }
    if extra:
        entry.update(extra)
    data = load_json(PUBLISHED, {})
    atomic_write_json(PUBLISHED, merge_published(data, entry))
    rows = load_queue()
    changed = False
    for item in rows:
        if item.get("pubid") == row.get("pubid"):
            item.update({"status": "published", "published_at": entry["published_at"],
                         "url": url, "slot": slot})
            changed = True
    if changed:
        save_queue(rows)
    return entry


def queue_remaining(rows: list[dict] | None = None) -> dict:
    rows = rows if rows is not None else load_queue()
    published = load_published()
    rework = rework_ids()
    deleted = published_deleted()
    done = {str(k) for k in published.keys()}
    left: list[dict] = []
    dead: list[dict] = []
    for r in rows:
        reason = skip_reason(r, published, rework, deleted, retry_rework=True)
        if reason == R_PUBLISHED:
            continue
        if reason:
            dead.append(r)
            continue
        left.append(r)
    ready = [r for r in left if r.get("pubid") not in rework]
    return {"total": len(rows), "left": len(left), "ready": len(ready),
            "rework": len(rework), "published": len(done), "dead": len(dead)}


# --- проверки перед публикацией ----------------------------------------------
def norm_title(text: str) -> str:
    s = (text or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'(),.:;!?—–\-\u00a0]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def similar_titles(a: str, b: str) -> bool:
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if min(len(na), len(nb)) >= 25 and (na in nb or nb in na):
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.9


def find_duplicate(title: str, published_items: list[dict]) -> dict | None:
    for item in published_items:
        if similar_titles(title, item.get("title") or ""):
            return item
    return None


def risky_numbers(text: str) -> list[str]:
    return sorted({m.group(0).strip() for m in NUMBER_RISK.finditer(text or "")})


def source_mentions(text: str) -> list[str]:
    return SOURCE_HINT.findall(text or "")


def article_sources(row: dict) -> list[str]:
    """Ссылки-источники из статьи сайта.

    В тексте черновика ссылки лежат в entityMap (hyperlink) и при извлечении
    plain-text теряются: остаётся подпись «[«Коммерсантъ» по опросу SuperJob]»
    без URL. Поэтому при проверке «цифры без источника» дополнительно смотрим
    исходную markdown-статью, на которой построен черновик.
    """
    art = str((row or {}).get("article") or "").strip().replace("/", "\\")
    if not art:
        return []
    path = ROOT / art
    try:
        if not path.exists():
            return []
        return source_mentions(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def cover_path(row: dict) -> Path | None:
    name = (row.get("cover") or "").strip()
    slug = (row.get("slug") or "").strip()
    candidates = []
    if name:
        candidates.append(COVERS / name)
    if slug:
        candidates += [COVERS / (slug + ".jpg"), COVERS / (slug + ".png"),
                       COVERS / (slug + ".jpeg")]
    for path in candidates:
        if path.exists():
            return path
    return None


def check_item(row: dict, published_items: list[dict],
               drafts: dict[str, dict] | None = None,
               published: dict | None = None,
               deleted: dict | None = None) -> list[str]:
    """Все предпубликационные проверки. Пустой список = можно публиковать."""
    problems: list[str] = []
    drafts = drafts if drafts is not None else load_drafts()
    pubid = str((row or {}).get("pubid") or "")

    # страховка: удалённый/пропущенный/ждущий капчи материал не публикуется
    # никогда, даже если его запросили напрямую (one / schedule / resume)
    status = row_status(row)
    published = load_published() if published is None else published
    deleted = published_deleted() if deleted is None else deleted
    if status in DEAD_STATUSES:
        problems.append("статус очереди «%s»: материал не публикуется" % status)
    elif pubid and pubid in deleted:
        problems.append("материал удалён из Дзена (published.json → _deleted): "
                        "повторная публикация запрещена")
    elif status in DONE_STATUSES or (pubid and pubid in published):
        problems.append("материал уже опубликован")

    draft = drafts.get(pubid) or {}
    text = (draft.get("text") or "").strip()
    chars = len(text) or int(row.get("chars") or 0)
    if chars < MIN_TEXT_CHARS:
        problems.append("текст короче %d знаков: %d" % (MIN_TEXT_CHARS, chars))

    if not draft.get("cover_id") and not cover_path(row):
        problems.append("нет обложки: ни в черновике, ни в static/covers")

    dup = find_duplicate(row.get("title") or "", published_items)
    if not dup:
        entry = load_published().get(str(row.get("pubid")))
        if isinstance(entry, dict) and entry.get("url"):
            dup = {"title": entry.get("title") or row.get("title"),
                   "url": entry.get("url")}
    if dup:
        problems.append("дубль с уже опубликованным: «%s»" % (dup.get("title") or "")[:80])

    numbers = risky_numbers(text)
    sources = source_mentions(text)
    if numbers and not sources:
        sources = article_sources(row)
    if numbers and not sources:
        problems.append("цифры без источника: " + ", ".join(numbers[:6]))

    low = text.lower()
    foreign = [m for m in FOREIGN_MARKERS if m in low]
    if foreign:
        problems.append("чужой регион/валюта: " + ", ".join(foreign[:3]))
    return problems


# --- слоты -------------------------------------------------------------------
def slot_key(when: dt.datetime) -> str:
    return when.strftime("%Y-%m-%d %H:%M")


def slot_label(when: dt.datetime) -> str:
    return when.strftime("%d.%m %H:%M") + " МСК"


def slot_for_now(now: dt.datetime, window_min: int = SLOT_WINDOW_MIN):
    """Текущий (догоняемый) слот: не позже window_min минут после начала."""
    for t in reversed(SLOT_TIMES):
        when = dt.datetime.combine(now.date(), t, tzinfo=MSK)
        if when <= now <= when + dt.timedelta(minutes=window_min):
            return when
    return None


def next_slot_times(now: dt.datetime, count: int) -> list[dt.datetime]:
    out: list[dt.datetime] = []
    day = now.date()
    guard = 0
    while len(out) < count and guard < 400:
        guard += 1
        for t in SLOT_TIMES:
            when = dt.datetime.combine(day, t, tzinfo=MSK)
            if when > now:
                out.append(when)
                if len(out) >= count:
                    break
        day += dt.timedelta(days=1)
    return out[:count]


def load_slots() -> dict:
    data = load_json(SLOTS_STATE, {})
    if isinstance(data, dict) and isinstance(data.get("slots"), dict):
        return data
    return {"slots": {}}


def mark_slot(when: dt.datetime, pubid: str, status: str, **extra) -> None:
    data = load_slots()
    data["slots"][slot_key(when)] = dict(
        {"pubid": pubid, "status": status, "at": iso_now()}, **extra)
    data["updated_at"] = iso_now()
    atomic_write_json(SLOTS_STATE, data)


def slot_used(when: dt.datetime) -> dict | None:
    return load_slots()["slots"].get(slot_key(when))


# --- публикация --------------------------------------------------------------
def parse_tags(raw: str) -> list[str]:
    if not raw:
        return []
    parts = [p.strip() for p in raw.split(",")] if "," in raw else raw.split()
    out = []
    for p in parts:
        p = p.strip().strip("«»\"'").strip()
        if p and len(p) <= 40 and p not in out:
            out.append(p)
    return out[:5]


def get_publication(t: cdp.Tab, pubid: str) -> tuple[dict | None, dict, str]:
    """Возвращает (публикация, ответ API, 'ok'|'captcha'|'error'|'missing')."""
    res = api(t, "GET", GET_PUB % pubid)
    if is_captcha_api_response(res):
        return None, res, "captcha"
    if res.get("status") != 200:
        return None, res, "error"
    try:
        data = json.loads(res["body"])
    except Exception:
        return None, res, "error"
    pubs = data.get("publications") or []
    return (pubs[0] if pubs else None), res, ("ok" if pubs else "missing")


def pub_status(pub: dict | None) -> str:
    if not pub:
        return "missing"
    return str(((pub.get("privateData") or {}).get("status")) or "")


def load_fp(t: cdp.Tab | None = None) -> str:
    """Отпечаток устройства из страницы (window.Greed.get())."""
    t = t or tab()
    try:
        raw = t.js("(async()=>{try{const g=await window.Greed.get();"
                   "return JSON.stringify(g)}catch(e){return ''}})()")
    except Exception:
        raw = ""
    if raw and len(raw) > 100:
        return raw
    cached = SHOTS / "publish-body.json"
    if cached.exists():
        try:
            fp = json.loads(json.loads(cached.read_text(encoding="utf-8"))["body"]).get("fp")
            if fp:
                return fp
        except Exception:
            pass
    raise SystemExit("не удалось получить fp-отпечаток (window.Greed.get)")


def build_body(p: dict, tags: list[str], fp: str, delay: dt.datetime | None,
               cover: dict | None = None) -> dict:
    content = p.get("content") or {}
    private = p.get("privateData") or {}
    preview = dict(content.get("preview") or {})
    if cover and not preview.get("image"):
        preview["image"] = cover
    body = {
        "id": p["id"],
        "preview": preview,
        "snippetFrozen": bool(private.get("snippetFrozen", False)),
        "hasNativeAds": bool(p.get("hasNativeAds", False)),
        "commentsFlagState": p.get("commentsFlagState") or "on",
        "delayedPublicationFlagState": "on" if delay else "off",
        "visibleComments": p.get("visibleComments") or "visible",
        "visibilityType": p.get("visibilityType") or "all",
        "premiumTariffs": p.get("premiumTariffs") or [],
        "customCommentsTitle": p.get("customCommentsTitle") or "",
        "articleContent": content.get("articleContent"),
        "maxCrosspostingSelected": bool(p.get("maxCrosspostingSelected", False)),
        "tagsInput": {"tags": tags, "detectedTagsShown": True},
        "darkPost": bool(p.get("darkPost", False)),
        "pixelsUpdate": {"active": False, "pixels": {}},
        "fp": fp,
    }
    if delay is not None:
        # Формат снят с живого запроса Студии (shots/schedule-capture.json):
        # "2026-11-30T06:00:32.000Z" — UTC ISO с миллисекундами.
        utc = delay.astimezone(dt.timezone.utc)
        body["requestedPublishTime"] = utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return body


def attach_cover(t: cdp.Tab, pubid: str, cover_filename: str) -> tuple[dict | None, dict]:
    """Прикрепляет нашу обложку с сайта через add-image-from-url."""
    url = COVER_BASE + cover_filename
    path = ("/editor-api/v2/add-image-from-url?publicationId=%s&url=%s&publisherId=%s"
            % (pubid, urllib.parse.quote(url, safe=""), CHANNEL_ID))
    res = api(t, "POST", path, {})
    if res.get("status") != 200:
        return None, res
    try:
        return json.loads(res["body"]), res
    except Exception:
        return None, res


PREVIEW_CARD_JS = r"""(() => {
  // карточка предпросмотра в панели «Публикация»: ищем <img> с CDN-обложкой
  const modal = [...document.querySelectorAll('[class*=modal],[class*=Modal]')]
    .filter(e => e.getBoundingClientRect().height > 300)[0];
  if (!modal) return JSON.stringify({ok: false, reason: 'панель не открыта'});
  const imgs = [...modal.querySelectorAll('img')].map(i => ({
    src: (i.currentSrc || i.src || '').slice(0, 200),
    w: i.naturalWidth, h: i.naturalHeight}));
  const cover = imgs.filter(i => /avatars|dzeninfra/.test(i.src));
  return JSON.stringify({ok: cover.length > 0, imgs: imgs.slice(0, 6),
    cover: cover.slice(0, 3)});
})()"""


def open_publish_dialog(t: cdp.Tab) -> bool:
    """Открывает панель «Публикация» в редакторе (кнопка в шапке)."""
    res = t.js("(() => { const b = document.querySelector("
               "'[data-testid=article-publish-btn]');"
               " if (!b) return 'none'; b.click(); return 'ok'; })()")
    if res != "ok":
        return False
    time.sleep(2.5)
    return True


def close_publish_dialog(t: cdp.Tab) -> None:
    try:
        t.js("(() => { const b = document.querySelector("
             "'[data-testid=publish-btn]');"
             " const x = [...document.querySelectorAll('button,[role=button]')]"
             "   .find(e => /^×$|^✕$|Close|Закрыть/.test((e.innerText||'').trim()));"
             " if (x) x.click(); return 1; })()")
    except Exception:
        pass


def preview_cover_state(t: cdp.Tab, pubid: str, shot_name: str | None = None) -> dict:
    """Проверка обложки в превью панели «Публикация» ДО публикации.

    Именно этой проверки не хватало: материал уходил в публикацию без обложки
    (владелец потом удалял его), а скрипт писал «опубликовано».
    """
    editor = EDITOR_URL % pubid
    try:
        t.goto(editor, wait=6)
        if not open_publish_dialog(t):
            return {"ok": False, "reason": "не открылась панель «Публикация»"}
        time.sleep(1.0)
        data = json.loads(t.js(PREVIEW_CARD_JS) or "{}")
        shot = None
        if shot_name:
            shot = screenshot(t, shot_name)
        close_publish_dialog(t)
        data["shot"] = str(shot) if shot else ""
        return data
    except Exception as exc:
        return {"ok": False, "reason": "ошибка проверки превью: %s" % exc}


SAVE_CONTENT_PATH = "/editor-api/v2/update-publication-content"


def update_content(t: cdp.Tab, pubid: str, pub: dict, preview: dict | None = None,
                   content_state: dict | None = None) -> dict:
    """Сохраняет черновик без публикации (тот же эндпоинт, что у редактора).

    Нужен, чтобы обложка и правки контента реально оседали в публикации:
    add-image-from-url только загружает файл в хранилище, а preview.image
    записывается этим запросом.
    """
    row = find_row(pubid) or {}
    content = dict(pub.get("content") or {})
    if preview is not None:
        content["preview"] = preview
    if content_state is not None:
        content["articleContent"] = {"contentState": json.dumps(content_state,
                                                               ensure_ascii=False)}
    body = {
        "id": pubid,
        "preview": content.get("preview") or {},
        "snippetFrozen": bool((pub.get("privateData") or {}).get("snippetFrozen", False)),
        "hasNativeAds": bool(pub.get("hasNativeAds", False)),
        "commentsFlagState": pub.get("commentsFlagState") or "on",
        "delayedPublicationFlagState": "off",
        "visibleComments": pub.get("visibleComments") or "visible",
        "visibilityType": pub.get("visibilityType") or "all",
        "premiumTariffs": pub.get("premiumTariffs") or [],
        "commentsPremiumTariffs": pub.get("commentsPremiumTariffs") or [],
        "customCommentsTitle": pub.get("customCommentsTitle") or "",
        "articleContent": content.get("articleContent") or {},
        "maxCrosspostingSelected": bool(pub.get("maxCrosspostingSelected", False)),
        "tagsInput": {"tags": parse_tags(row.get("tags") or ""), "detectedTagsShown": True},
        "darkPost": bool(pub.get("darkPost", False)),
        "pixelsUpdate": {"active": False, "pixels": {}},
        "fp": load_fp(t),
    }
    res = api(t, "POST", SAVE_CONTENT_PATH + "?publisherId=" + CHANNEL_ID, body)
    (SHOTS / ("save-cover-%s.json" % pubid)).write_text(
        json.dumps(res, ensure_ascii=False, indent=1)[:200000], encoding="utf-8")
    return res


def set_preview_cover(t: cdp.Tab, pubid: str, pub: dict, img: dict) -> bool:
    """Записывает preview.image = загруженная картинка. True — если сохранилось."""
    preview = dict((pub.get("content") or {}).get("preview") or {})
    preview["image"] = img
    res = update_content(t, pubid, pub, preview=preview)
    if is_captcha_api_response(res):
        log("капча при сохранении обложки %s" % pubid)
        return False
    if res.get("status") != 200:
        log("обложка не сохранилась %s: %s %s" % (pubid, res.get("status"),
                                                  str(res.get("body"))[:200]))
        return False
    pub2, _, _ = get_publication(t, pubid)
    got = (((pub2 or {}).get("content") or {}).get("preview") or {}).get("image") or {}
    return bool(got.get("id"))


COVER_CDN = "https://avatars.dzeninfra.ru/get-%s/%s/%s/%s"

COVER_CDN_JS = r"""(() => {
  const img = %s;
  if (!img) return Promise.resolve(JSON.stringify({ok: false, reason: 'нет данных картинки'}));
  const ns = img.namespace || 'zen_doc';
  const group = img.groupId || 271828;
  const name = img.imageName || img.id;
  const sizes = img.sizes || {};
  const size = sizes['lazy_smart_crop_1280x720'] ? 'lazy_smart_crop_1280x720'
    : (sizes['scale_1200'] ? 'scale_1200' : 'scale_2400');
  const url = 'https://avatars.dzeninfra.ru/get-' + ns + '/' + group + '/' + name + '/' + size;
  return new Promise(res => {
    const im = new Image();
    const to = setTimeout(() => res(JSON.stringify({ok: false, url: url, reason: 'таймаут'})), 12000);
    im.onload = () => { clearTimeout(to);
      res(JSON.stringify({ok: im.naturalWidth > 100 && im.naturalHeight > 60, url: url,
                          w: im.naturalWidth, h: im.naturalHeight, size: size})); };
    im.onerror = () => { clearTimeout(to);
      res(JSON.stringify({ok: false, url: url, reason: 'картинка не открылась'})); };
    im.src = url;
  });
})()"""


def cover_cdn_ok(t: cdp.Tab, img: dict) -> dict:
    """Проверяет, что обложка реально отдаётся CDN — по живой загрузке картинки.

    Панель «Публикация» рисует в карточке заглушку канала, а не обложку,
    поэтому проверять «по превью в панели» нельзя: это даёт ложное «ок».
    """
    try:
        raw = t.js(COVER_CDN_JS % json.dumps(img))
        return json.loads(raw or "{}")
    except Exception as exc:
        return {"ok": False, "reason": "проверка CDN не удалась: %s" % exc}


def ensure_cover_verified(t: cdp.Tab, row: dict, pubid: str) -> dict:
    """Гарантирует обложку из static/covers и подтверждает её в превью.

    Возвращает {"ok": bool, "cover": dict|None, "problems": [...], "evidence": {...}}
    """
    problems: list[str] = []
    path = cover_path(row)
    if not path:
        return {"ok": False, "cover": None, "evidence": {},
                "problems": ["нет обложки: файла нет в static/covers"]}

    pub, _, kind = get_publication(t, pubid)
    if not pub:
        return {"ok": False, "cover": None, "evidence": {},
                "problems": ["публикация недоступна: %s" % kind]}
    cover = ((pub.get("content") or {}).get("preview") or {}).get("image")
    if not cover:
        log("прикрепляю обложку из static/covers: %s" % path.name)
        cover, cres = attach_cover(t, pubid, path.name)
        if not cover:
            return {"ok": False, "cover": None, "evidence": {"attach": str(cres)[:300]},
                    "problems": ["обложка не прикрепилась: %s" % str(cres.get("body"))[:200]]}
        # add-image-from-url только загружает файл: preview.image надо записать
        if not set_preview_cover(t, pubid, pub, cover):
            problems.append("обложка загружена, но не записалась в preview.image")
        time.sleep(1)
        pub, _, _ = get_publication(t, pubid)
        cover = (((pub or {}).get("content") or {}).get("preview") or {}).get("image")

    if not (cover or {}).get("id"):
        problems.append("обложка не появилась в данных публикации")

    # объективное подтверждение: обложка отдаётся CDN и открывается
    cdn = cover_cdn_ok(t, cover or {})
    if not cdn.get("ok"):
        problems.append("обложка не открывается по CDN: %s" % (cdn.get("reason") or cdn.get("url")))
    ev = {"cdn": cdn, "shot": ""}
    try:
        shot = screenshot(t, "cover-%s.png" % pubid[-8:])
        ev["shot"] = str(shot) if shot else ""
    except Exception:
        pass
    return {"ok": not problems, "cover": cover, "evidence": ev, "problems": problems,
            "cover_file": path.name}


def screenshot(t: cdp.Tab, name: str, retries: int = 2) -> Path | None:
    path = SHOTS / name
    for attempt in range(retries + 1):
        try:
            t.shot(path)
            return path
        except Exception as exc:
            log("скриншот не сделан (попытка %d): %s" % (attempt + 1, exc))
            time.sleep(1.0)
            if attempt < retries:
                try:
                    tab().shot(path)          # свежее подключение к той же вкладке
                    return path
                except Exception as exc2:
                    log("повторный скриншот не удался: %s" % exc2)
    return None


def captcha_shot(t: cdp.Tab, pubid: str) -> Path | None:
    """Капча VK рисуется в отдельном iframe — ждём отрисовку, потом снимаем."""
    ts = now_msk().strftime("%Y%m%d-%H%M%S")
    try:
        cap = detect_captcha(t)
        if cap.get("iframes") or cap.get("captcha"):
            time.sleep(2.0)
    except Exception:
        pass
    return screenshot(t, "captcha-%s-%s.png" % (ts, (pubid or "")[:8]))


def pause_on_captcha(t: cdp.Tab, row: dict, signals: list[str], link: str = "",
                     shot: Path | None = None, slot: str = "",
                     resume_count: int | None = None) -> dict:
    """Скриншот + Telegram + состояние «ждёт подтверждения». Не падает."""
    shot = shot or captcha_shot(t, row.get("pubid") or "")
    fields = {
        "pubid": row.get("pubid"),
        "title": row.get("title"),
        "slot": slot or None,
        "screenshot": str(shot.relative_to(ROOT)) if shot else "",
        "captcha_link": link or "",
        "signals": signals,
        "rustdesk": {"id": RUSTDESK_ID, "password": RUSTDESK_PASSWORD},
        "resume_count": resume_count if resume_count is not None
        else int(load_captcha_state().get("resume_count") or 0),
    }
    write_captcha_state(**fields)
    log("КАПЧА: публикация %s приостановлена, ждёт подтверждения (%s)"
        % (row.get("pubid"), "; ".join(signals)[:160]))
    notify_captcha(row, shot, link, signals)
    return {"status": "waiting_captcha", "pubid": row.get("pubid"),
            "screenshot": str(shot) if shot else "", "signals": signals}


def click_js(t: cdp.Tab, expression: str) -> str:
    try:
        return str(t.js("(() => { %s })()" % expression))
    except Exception as exc:
        return "ОШИБКА: %s" % exc


def click_publish_button(t: cdp.Tab) -> str:
    return click_js(t, """
      const b = [...document.querySelectorAll('button,[role=button]')]
        .filter(e => (e.textContent||'').trim() === 'Опубликовать'
                 && e.getBoundingClientRect().width > 0);
      if (!b.length) return 'НЕ НАЙДЕНО';
      b[0].click(); return 'ok';""")


def click_confirm_button(t: cdp.Tab) -> str:
    return click_js(t, """
      const all = [...document.querySelectorAll('button,[role=button]')]
        .filter(e => (e.textContent||'').trim() === 'Опубликовать'
                 && e.getBoundingClientRect().width > 0);
      if (!all.length) return 'НЕ НАЙДЕНО';
      const inDialog = all.filter(e => e.closest('[role=dialog],[class*=modal],[class*=Modal]'));
      const target = (inDialog.length ? inDialog : all).pop();
      target.click(); return 'ok (' + all.length + ')';""")


def publish_item_via_ui(t: cdp.Tab, row: dict, pubid: str, slot: str, tags: list[str]) -> dict:
    """Ручной выпуск: клики «Опубликовать» в редакторе Студии, как это делает человек.

    Никакого POST-запроса публикации: открываем черновик в Студии, нажимаем
    «Опубликовать» (кнопка в редакторе), затем подтверждаем в панели. Если
    появляется капча — фиксируем и ждём подтверждения владельца, как раньше.
    """
    log("ручной выпуск через интерфейс Студии: %s" % pubid)
    res = surface_captcha_dialog(t, row)
    st = res.get("status")
    if st == "published":
        return finalize_success(t, row, slot, tags, source="ui-manual")
    if st == "captcha":
        cap = res.get("cap") or {}
        signals = ["капча в интерфейсе при ручной публикации"] + list(cap.get("signals") or [])
        return pause_on_captcha(t, row, signals, link=res.get("link") or "",
                                shot=res.get("shot"), slot=slot)
    # неясный исход — перепроверяем статус
    pub, _, kind = get_publication(t, pubid)
    if pub_status(pub) == "published":
        return finalize_success(t, row, slot, tags, source="ui-manual")
    log("ручной выпуск: статус неясен (%s) — проверьте Студию" % st)
    return {"status": "pending_verification", "pubid": pubid, "detail": str(res)[:240]}


def surface_captcha_dialog(t: cdp.Tab, row: dict) -> dict:
    """Открывает экран публикации и кликает «Опубликовать», чтобы капча была видна.

    Это штатное действие пользователя; капча не обходится. Может закончиться
    публикацией, если капчу уже подтвердили.
    """
    pubid = row.get("pubid") or ""
    log("открываю экран публикации %s, чтобы показать капчу владельцу" % pubid)
    try:
        t.goto(EDITOR_URL % pubid, wait=6)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
    cap = detect_captcha(t)
    if cap["captcha"]:
        return {"status": "captcha", "cap": cap, "shot": captcha_shot(t, pubid),
                "link": (cap.get("iframes") or [""])[0]}
    r1 = click_publish_button(t)
    time.sleep(3)
    r2 = click_confirm_button(t)
    log("клики «Опубликовать»: %s / %s" % (r1, r2))
    for i in range(40):
        time.sleep(1)
        cap = detect_captcha(t)
        if cap["captcha"]:
            return {"status": "captcha", "cap": cap, "shot": captcha_shot(t, pubid),
                    "link": (cap.get("iframes") or [""])[0], "clicks": [r1, r2]}
        if i % 5 == 4:
            pub, res, kind = get_publication(t, pubid)
            if kind == "captcha":
                return {"status": "captcha",
                        "cap": {"signals": ["ответ API: captcha-required-error"]},
                        "link": captcha_link_from_response(res),
                        "shot": captcha_shot(t, pubid), "clicks": [r1, r2]}
            if pub_status(pub) == "published":
                return {"status": "published", "clicks": [r1, r2]}
    return {"status": "unknown", "clicks": [r1, r2],
            "shot": screenshot(t, "publish-post-%s.png" % pubid[:8])}


def find_live_url(t: cdp.Tab, pubid: str) -> str:
    for attempt in range(3):
        for item in fetch_live_published(t):
            if str(item.get("pubid")) == str(pubid) and item.get("url"):
                return item["url"]
        time.sleep(3)
    return ""


def published_cover(t: cdp.Tab, pubid: str) -> dict | None:
    """Обложка уже опубликованного материала (проверка, а не обещание)."""
    try:
        pub, _, kind = get_publication(t, pubid)
    except Exception:
        return None
    if not pub:
        return None
    return ((pub.get("content") or {}).get("preview") or {}).get("image") or None


def repair_published_cover(t: cdp.Tab, pubid: str, row: dict) -> dict:
    """Ставит обложку уже опубликованному материалу и публикует правку.

    Проверено живьём на 6b095eebc77e7d324ba47a4e: тело публикации с
    preview.image уходит, но Dzen его НЕ применяет при самой публикации;
    работает цепочка add-image-from-url -> update-publication-content ->
    update-publication-content-and-publish (правка уже опубликованного).
    """
    path = cover_path(row)
    if not path:
        return {"ok": False, "reason": "нет файла обложки в static/covers"}
    pub, _, _ = get_publication(t, pubid)
    if not pub:
        return {"ok": False, "reason": "публикация недоступна"}
    have = (((pub.get("content") or {}).get("preview") or {}).get("image") or {}).get("id")
    if have:
        return {"ok": True, "image_id": have, "action": "уже была"}
    img, cres = attach_cover(t, pubid, path.name)
    if not img:
        return {"ok": False, "reason": "не загрузилась: %s" % str(cres.get("body"))[:160]}
    if not set_preview_cover(t, pubid, pub, img):
        return {"ok": False, "reason": "preview.image не сохранился"}
    pub2, _, _ = get_publication(t, pubid)
    img2 = (((pub2 or {}).get("content") or {}).get("preview") or {}).get("image")
    if not (img2 or {}).get("id"):
        return {"ok": False, "reason": "обложка исчезла после сохранения"}
    body = build_body(pub2, parse_tags(row.get("tags") or ""), load_fp(t), None, img2)
    res = api(t, "POST", PUBLISH_PATH + "?publisherId=" + CHANNEL_ID, body)
    if is_captcha_api_response(res):
        return {"ok": False, "reason": "капча при сохранении правки", "captcha": True}
    if res.get("status") != 200:
        return {"ok": False, "reason": "правка не прошла: %s" % str(res.get("body"))[:160]}
    time.sleep(3)
    pub3, _, _ = get_publication(t, pubid)
    img3 = (((pub3 or {}).get("content") or {}).get("preview") or {}).get("image")
    ok = bool((img3 or {}).get("id"))
    return {"ok": ok, "image_id": (img3 or {}).get("id"),
            "action": "прикреплена и опубликована" if ok else "не подтвердилась"}


def assign_to_suite(t: cdp.Tab, row: dict, pubid: str) -> dict:
    """Раскладывает материал в подборку своей рубрики (scripts/dzen_collections.py).

    Подборка — вспомогательный шаг: любая ошибка (нет подборки, нет прав,
    капча, сеть) только пишется в лог и не мешает публикации.
    """
    try:
        import dzen_collections  # noqa: WPS433 — ленивый импорт: модуль не обязателен
        result = dzen_collections.assign_after_publish(t, pubid, row)
    except Exception as exc:  # подборки не должны ломать публикацию
        log("подборка не обновлена (не критично): %s | %s" % (pubid, exc))
        return {"ok": False, "reason": str(exc), "suite": "", "rubric": ""}
    if result.get("ok"):
        log("подборка: %s -> «%s»" % (pubid, result.get("suite")))
    else:
        log("подборка не обновлена (не критично): %s | %s"
            % (pubid, result.get("reason") or "причина неизвестна"))
    return result


def finalize_success(t: cdp.Tab, row: dict, slot: str = "", tags: list[str] | None = None,
                     source: str = "api") -> dict:
    """Фиксирует публикацию: ссылка, скриншот, published.json, очередь, Telegram.

    Перед записью успеха проверяет обложку у ОПУБЛИКОВАННОГО материала:
    без неё «опубликовано» не пишем (именно так ушёл в ленту материал без
    картинки, который владелец потом удалил).
    """
    pubid = row.get("pubid") or ""
    cover = published_cover(t, pubid)
    cover_ok = bool((cover or {}).get("id"))
    if not cover_ok:
        rep = repair_published_cover(t, pubid, row)
        log("обложка опубликованного материала: %s" % json.dumps(rep, ensure_ascii=False)[:200])
        if rep.get("ok"):
            cover_ok = True
            cover = published_cover(t, pubid) or {"id": rep.get("image_id")}
    url = find_live_url(t, pubid)
    shot = None
    if url:
        try:
            t.goto(url, wait=6)
            shot = screenshot(t, "published-%s-%s.png"
                              % (now_msk().strftime("%Y%m%d-%H%M%S"), pubid[:8]))
            t.goto(PUBLIST, wait=3)
        except Exception as exc:
            log("не удалось снять скриншот публикации: %s" % exc)
    else:
        shot = screenshot(t, "published-%s.png" % pubid[:8])
    record_published(row, url, shot, slot=slot, tags=tags,
                     extra={"source": source, "cover": bool(cover_ok),
                            "cover_id": (cover or {}).get("id") or "",
                            "cover_image": (cover or {}).get("imageName") or ""})
    suite = assign_to_suite(t, row, pubid)
    if slot:
        try:
            when = dt.datetime.strptime(slot, "%Y-%m-%d %H:%M").replace(tzinfo=MSK)
            mark_slot(when, row.get("pubid") or "", "published", url=url)
        except Exception:
            pass
    clear_captcha_state("published")
    remaining = queue_remaining()
    title = escape_html(row.get("title") or "")
    link_line = '<a href="%s">Читать на Дзене</a>' % escape_html(url) if url else "ссылка появится в студии"
    cover_line = "Обложка: ✅ на месте" if cover_ok else "Обложка: ⚠️ НЕ подтверждена"
    suite_line = ("Подборка: «%s»" % suite.get("suite")) if suite.get("ok") \
        else "Подборка: не добавлена (см. лог)"
    text = ("✅ <b>Опубликовано в Дзене</b>\n\n"
            "«%s»\n%s\n\n"
            "%s\n"
            "%s\n"
            "Слот: %s\n"
            "Остаток очереди: <b>%d</b> (готовы к публикации: %d, на доработку: %d)") % (
        title, link_line, cover_line, suite_line, slot or "вне слотов",
        remaining["left"], remaining["ready"], remaining["rework"])
    notify(text, str(shot) if shot else None)
    if not cover_ok:
        log("ВНИМАНИЕ: %s опубликован БЕЗ подтверждённой обложки" % pubid)
        notify("⚠️ <b>Опубликовано без обложки</b>\n\n«%s»\n%s\n\n"
               "Проверьте карточку в студии: материал мог уйти в ленту без картинки."
               % (title, url or "ссылка не найдена"))
    log("ОПУБЛИКОВАНО %s | %s | обложка=%s | %s"
        % (pubid, url or "без ссылки", "да" if cover_ok else "НЕТ", row.get("title")))
    return {"status": "published", "pubid": pubid, "url": url, "cover_ok": cover_ok,
            "suite": suite.get("suite") or "", "suite_ok": bool(suite.get("ok")),
            "screenshot": str(shot) if shot else "", "remaining": remaining}


def publish_item(t: cdp.Tab, row: dict, slot: str = "", tags: list[str] | None = None,
                 delay: dt.datetime | None = None, notify: bool = True) -> dict:
    """Полный цикл публикации одного материала с проверкой капчи после каждого шага."""
    pubid = row.get("pubid") or ""
    state = load_captcha_state()
    if state.get("state") == WAITING:
        log("публикация заблокирована: капча ждёт подтверждения "
            "(pubid %s). Команда: resume" % state.get("pubid"))
        return {"status": "blocked_captcha", "waiting": state.get("pubid")}

    rd = check_rustdesk()
    atomic_write_json(REMOTE_STATE, {"ok": rd["ok"], "checked_at": iso_now(), "info": rd})
    log(rustdesk_summary(rd))
    if not rd["ok"]:
        notify_remote_down(rd)
        return {"status": "remote_down", "rustdesk": rd}

    live = fetch_live_published(t)
    problems = check_item(row, live)
    if problems:
        record_rework(row, problems, source="publish")
        log("НА ДОРАБОТКУ %s: %s" % (pubid, "; ".join(problems)))
        return {"status": "rework", "pubid": pubid, "problems": problems}

    pub, res, kind = get_publication(t, pubid)
    if kind == "captcha":
        return pause_on_captcha(t, row, ["ответ API: captcha-required-error"],
                                link=captcha_link_from_response(res), slot=slot)
    if kind != "ok":
        return {"status": "error", "pubid": pubid,
                "detail": "GET публикации: %s %s" % (res.get("status"),
                                                     str(res.get("body"))[:200])}
    if pub_status(pub) == "published":
        log("%s уже опубликован — фиксирую" % pubid)
        return finalize_success(t, row, slot, tags, source="already")

    # обложка: своя из static/covers, при отсутствии — add-image-from-url
    cover = ((pub.get("content") or {}).get("preview") or {}).get("image")
    if not cover or not (cover or {}).get("id"):
        path = cover_path(row)
        if not path:
            problems = ["нет обложки: ни в черновике, ни в static/covers"]
            record_rework(row, problems, source="publish")
            return {"status": "rework", "pubid": pubid, "problems": problems}
        log("прикрепляю обложку %s" % path.name)
        cover, cres = attach_cover(t, pubid, path.name)
        if is_captcha_api_response(cres):
            return pause_on_captcha(t, row, ["ответ API add-image: captcha-required-error"],
                                    link=captcha_link_from_response(cres), slot=slot)
        if not cover:
            problems = ["обложка не прикрепилась: %s" % str(cres.get("body"))[:200]]
            record_rework(row, problems, source="publish")
            return {"status": "rework", "pubid": pubid, "problems": problems}
        pub2, res2, kind2 = get_publication(t, pubid)
        if kind2 == "captcha":
            return pause_on_captcha(t, row,
                                    ["ответ API после обложки: captcha-required-error"],
                                    link=captcha_link_from_response(res2), slot=slot)
        if pub2:
            pub = pub2
        draft_cover = (((pub or {}).get("content") or {}).get("preview") or {}).get("image")
        # обложка может ещё не быть в превью черновика — её подставит тело публикации
        cover = draft_cover or (cover if isinstance(cover, dict) and cover.get("id") else None)
        if not cover:
            return {"status": "error", "pubid": pubid, "detail": "обложка не появилась в черновике"}

    # --- ГЕЙТ: обложка обязана быть видна в превью панели «Публикация» -------
    gate = ensure_cover_verified(t, row, pubid)
    if not gate["ok"]:
        problems = ["обложка не подтверждена — публикация отменена: " + "; ".join(gate["problems"])]
        record_rework(row, problems, source="publish-cover-gate")
        log("гейт обложки не пройден %s: %s" % (pubid, problems[0][:160]))
        notify("⛔ <b>Публикация отменена: нет обложки</b>\n\n«%s»\n%s\n\n"
               "Материал не опубликован — так он не попадёт в ленту без картинки."
               % (escape_html(row.get("title") or ""),
                  "\n".join("• " + escape_html(p[:160]) for p in gate["problems"][:3])),
               gate["evidence"].get("shot") or None)
        return {"status": "rework", "pubid": pubid, "problems": problems,
                "cover_gate": gate["evidence"]}
    cover = gate["cover"] or cover
    log("обложка подтверждена в превью: %s" % gate.get("cover_file"))

    cap = detect_captcha(t)
    if cap["captcha"]:
        return pause_on_captcha(t, row, cap["signals"], slot=slot)

    tags = tags if tags is not None else parse_tags(row.get("tags") or "")
    if publish_mode() == "ui":
        return publish_item_via_ui(t, row, pubid, slot, tags)
    try:
        fp = load_fp(t)
    except SystemExit as exc:
        return {"status": "error", "pubid": pubid, "detail": str(exc)}
    body = build_body(pub, tags, fp, delay, cover)
    res = api(t, "POST", PUBLISH_PATH + "?publisherId=" + CHANNEL_ID, body)
    (SHOTS / ("publish-response-%s.json" % pubid)).write_text(
        json.dumps(res, ensure_ascii=False, indent=1)[:200000], encoding="utf-8")
    if is_captcha_api_response(res):
        api_link = captcha_link_from_response(res)
        # показать капчу владельцу в интерфейсе (API-запрос её не рисует)
        surfaced = surface_captcha_dialog(t, row)
        if surfaced.get("status") == "published":
            return finalize_success(t, row, slot, tags, source="ui-after-captcha")
        if surfaced.get("status") == "captcha":
            cap = surfaced.get("cap") or {}
            signals = ["ответ API: captcha-required-error"]
            signals += cap.get("signals") or ["диалог капчи в интерфейсе"]
            return pause_on_captcha(t, row, signals,
                                    link=surfaced.get("link") or api_link,
                                    shot=surfaced.get("shot"), slot=slot)
        return pause_on_captcha(t, row, ["ответ API: captcha-required-error"],
                                link=api_link, slot=slot)
    if res.get("status") != 200:
        return {"status": "error", "pubid": pubid,
                "detail": "publish: %s %s" % (res.get("status"), str(res.get("body"))[:300])}

    time.sleep(2)
    cap = detect_captcha(t)
    if cap["captcha"]:
        return pause_on_captcha(t, row, cap["signals"], slot=slot)
    after, ares, akind = get_publication(t, pubid)
    if akind == "captcha":
        return pause_on_captcha(t, row, ["ответ API после публикации: captcha-required-error"],
                                link=captcha_link_from_response(ares), slot=slot)
    status = pub_status(after)
    if status != "published":
        time.sleep(3)
        after, _, _ = get_publication(t, pubid)
        status = pub_status(after)
    if status == "published":
        return finalize_success(t, row, slot, tags, source="api")
    if notify:
        notify("⚠️ Публикация «%s» отправлена, но статус «%s». Проверьте студию."
               % (escape_html(row.get("title") or ""), status or "неизвестен"))
    return {"status": "pending_verification", "pubid": pubid, "state": status}


# --- живой список опубликованного -------------------------------------------
def fetch_live_published(t: cdp.Tab) -> list[dict]:
    """Живой список «Опубликовано» из студии (editor-api v3)."""
    ensure_origin(t)
    res = api(t, "GET", LIST_PATH)
    items: list[dict] = []
    if res.get("status") == 200:
        try:
            data = json.loads(res["body"])
        except Exception:
            data = {}
        for p in data.get("publications") or []:
            if not isinstance(p, dict):
                continue
            prev = (p.get("content") or {}).get("preview") or {}
            url = p.get("commonUrl") or ""
            items.append({
                "pubid": p.get("id"),
                "title": (prev.get("title") or "").strip(),
                "url": ("https://dzen.ru" + url) if url.startswith("/") else url,
                "status": p.get("status"),
                "publishTime": p.get("publishTime"),
            })
    if items:
        atomic_write_json(LIVE_CACHE, {"fetched_at": iso_now(), "count": len(items),
                                       "items": items})
        return items
    cached = load_json(LIVE_CACHE, {})
    if isinstance(cached, dict) and cached.get("items"):
        log("живой список недоступен — беру кеш %s" % LIVE_CACHE)
        return cached["items"]
    cat = load_json(CATALOG, {})
    if isinstance(cat, dict) and cat.get("published"):
        log("живой список недоступен — беру catalog.json")
        return [{"pubid": p.get("id"), "title": p.get("title") or "",
                 "url": "", "status": "published"} for p in cat["published"]]
    return []


# --- проверки и план ---------------------------------------------------------
def collect_queue_state(t: cdp.Tab) -> dict:
    live = fetch_live_published(t)
    drafts = load_drafts()
    state = build_ready(load_queue(), live, drafts)
    return {"live": live, "drafts": drafts, **state,
            "rework": rework_ids(), "deleted": published_deleted()}


def print_plan(ready: list[dict], now: dt.datetime | None = None) -> list[tuple]:
    now = now or now_msk()
    if not ready:
        print("  (нет готовых материалов — публиковать нечего)")
        return []
    slots = next_slot_times(now, len(ready))
    plan = list(zip(slots, ready))
    for i, (when, row) in enumerate(plan):
        mark = "  " if i < 8 else "   "
        print("%s%s — %s | %s" % (mark, slot_label(when), row.get("pubid"),
                                  row.get("title", "")[:70]))
    if len(plan) > 8:
        print("   … ещё %d материалов — в следующие слоты" % (len(plan) - 8))
    days = len({w.date() for w, _ in plan})
    print("  итого: %d материалов на %d дн. (%d слотов в день: %s)"
          % (len(plan), days, len(SLOT_TIMES), ", ".join(SLOT_LABELS)))
    return plan


def cmd_check() -> None:
    rd = check_rustdesk()
    print("=== RustDesk ===")
    print(rustdesk_summary(rd))
    print("  служба: %s (%s), процессов: %d, exe: %s"
          % (rd.get("service"), rd.get("startType") or "—", rd.get("processes", 0),
             "есть" if rd.get("exe") else "нет"))
    print("\n=== Капча ===")
    st = load_captcha_state()
    if st.get("state") == WAITING:
        print("ждёт подтверждения с %s: %s" % (st.get("since"), st.get("title")))
        print("  скриншот: %s" % st.get("screenshot"))
        print("  команда: python scripts/dzen_publish_api.py resume")
    else:
        print("нет ожидания подтверждения (%s)" % (st.get("reason") or CLEAR))
    print("\n=== Очередь ===")
    rem = queue_remaining()
    print("всего %d | опубликовано %d | на доработке %d | кандидаты %d "
          "(живая проверка: dry-run)"
          % (rem["total"], rem["published"], rem["rework"], rem["ready"]))
    now = now_msk()
    cur = slot_for_now(now)
    print("сейчас %s; текущий слот: %s" % (now.strftime("%d.%m %H:%M МСК"),
                                           slot_label(cur) if cur else "вне окна"))
    nxt = next_slot_times(now, 1)
    if nxt:
        print("ближайший слот: %s" % slot_label(nxt[0]))


def cmd_dry_run(args: list[str]) -> dict:
    limit = 0
    if "--limit" in args:
        i = args.index("--limit")
        try:
            limit = int(args[i + 1])
        except Exception:
            limit = 0
    t = tab()
    now = now_msk()
    print("=== Проверка окружения (%s) ===" % now.strftime("%d.%m.%Y %H:%M МСК"))
    rd = check_rustdesk()
    print(rustdesk_summary(rd))
    if not rd["ok"]:
        print("  !!! публикация будет остановлена: удалённый доступ не работает")
    st = load_captcha_state()
    print("Капча: %s" % (WAITING_RU if st.get("state") == WAITING else "нет ожидания"))
    print("Вкладка Chrome: %s" % tab_url(t)[:100])

    state = collect_queue_state(t)
    live = state["live"]
    print("Живой список «Опубликовано»: %d" % len(live))
    if not live:
        print("  !!! не удалось получить список — проверка дублей ограничена")

    ready, blocked, done = state["ready"], state["blocked"], state["done"]
    skipped = state["skipped"]
    print("\n=== Очередь (queue.json) ===")
    print("всего: %d | уже опубликовано: %d | готовы к публикации: %d | "
          "на доработку: %d | исключено: %d"
          % (len(load_queue()), len(done), len(ready), len(blocked), len(skipped)))

    print("\n=== Готовы к публикации ===")
    for row in ready[:limit or len(ready)]:
        print("  P%s %s %5d зн. | %s" % (row.get("priority"), row.get("pubid"),
                                          int(row.get("chars") or 0),
                                          (row.get("title") or "")[:70]))
    if not ready:
        print("  (нет)")

    pending = st.get("pubid") if st.get("state") == WAITING else None
    if pending:
        print("\n=== Ждёт подтверждения капчи ===")
        print("  %s | %s" % (pending, (st.get("title") or "")[:70]))
        print("  скриншот: %s" % st.get("screenshot"))
        print("  на слот не назначается: завершится командой resume/watch")

    if skipped:
        print("\n=== Исключено из очереди (не публикуется) ===")
        for row, reason in skipped[:limit or len(skipped)]:
            print("  %s | %s" % (row.get("pubid"), (row.get("title") or "")[:55]))
            print("      - %s" % reason_text(reason))

    if blocked:
        print("\n=== На доработку (rework.json) ===")
        for row, problems in blocked[:limit or len(blocked)]:
            print("  %s | %s" % (row.get("pubid"), (row.get("title") or "")[:60]))
            for p in problems[:3]:
                print("      - %s" % p)
        retry = sum(1 for row, _ in blocked
                    if str(row.get("pubid")) in state["rework"])
        if retry:
            print("  (%d из них отмечены в rework.json ранее; "
                  "--retry-rework перепроверит их)" % retry)

    print("\n=== План по слотам (МСК) ===")
    plan_ready = [r for r in ready if str(r.get("pubid")) != pending]
    plan = print_plan(plan_ready, now)
    cur = slot_for_now(now)
    if plan_ready and cur:
        row = plan_ready[0]
        used = slot_used(cur)
        if used:
            print("\nТекущий слот %s уже отработан: %s (%s)"
                  % (slot_label(cur), used.get("pubid"), used.get("status")))
        else:
            print("\nТекущий слот %s: будет опубликован %s — «%s»"
                  % (slot_label(cur), row.get("pubid"), (row.get("title") or "")[:70]))
    elif plan_ready:
        print("\nСейчас вне окна публикации — следующий слот: %s"
              % slot_label(next_slot_times(now, 1)[0]))
    print("\nСухой прогон: ничего не опубликовано, уведомления не отправлялись.")
    return {"ok": rd["ok"], "ready": len(ready), "blocked": len(blocked),
            "skipped": len(skipped), "live": len(live), "pending_captcha": pending,
            "plan": [(w.isoformat(), r.get("pubid")) for w, r in plan]}


def pick_next(t: cdp.Tab, retry_rework: bool = False,
              skipped: list | None = None, prefer_trend: bool = False) -> tuple[dict | None, list]:
    """Первый материал, прошедший проверки. Возвращает (row, новые_проблемы).

    Отбор идёт через build_ready: удалённые, skip, уже опубликованные и
    ждущие капчи материалы в кандидаты не попадают вовсе.
    """
    live = fetch_live_published(t)
    state = build_ready(load_queue(), live, load_drafts(),
                        retry_rework=retry_rework)
    fresh: list[tuple[dict, list[str]]] = []
    for row, problems in state["blocked"]:
        record_rework(row, problems, source="publish")
        fresh.append((row, problems))
    if skipped is not None:
        skipped.extend(state["skipped"])
    ready = state["ready"]
    if ready:
        if prefer_trend:
            for r in ready:
                if is_trend_row(r):
                    return r, fresh
        return ready[0], fresh
    return None, fresh


def notify_rework(items: list[tuple[dict, list[str]]]) -> None:
    if not items:
        return
    if len(items) == 1:
        row, problems = items[0]
        text = ("📝 <b>Материал отправлен на доработку</b>\n\n"
                "«%s»\n%s\n\nПубликация не выполнена. Исправьте и уберите запись "
                "из <code>dzen-manual\\rework.json</code>." % (
                    escape_html(row.get("title") or ""),
                    "\n".join("• " + escape_html(p) for p in problems[:6])))
        notify(text)
        return
    lines = ["📝 <b>На доработку: %d материалов</b>" % len(items), ""]
    for row, problems in items[:10]:
        lines.append("• «%s» — %s" % (escape_html((row.get("title") or "")[:60]),
                                      escape_html(problems[0])[:120]))
    if len(items) > 10:
        lines.append("… и ещё %d" % (len(items) - 10))
    lines += ["", "Подробности: <code>dzen-manual\\rework.json</code>"]
    notify("\n".join(lines))


MIN_GAP_MINUTES = 55   # пауза между публикациями (анти-спам)


def last_published_at():
    """Время последней РЕАЛЬНОЙ публикации — только по журналу.

    slots.json не используем: туда пишутся и неудачные попытки отложенной
    постановки, из-за чего анти-спам ложно считал публикацию свежей.
    """
    latest = None
    log = MAN.parent / "logs" / "publish.log"
    if not log.exists():
        return None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-400:]:
        if "ОПУБЛИКОВАНО" not in line:
            continue
        m = re.search(r"\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]", line)
        if not m:
            continue
        try:
            stamp = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=MSK)
        except ValueError:
            continue
        if latest is None or stamp > latest:
            latest = stamp
    return latest


def cmd_publish(args: list[str]) -> dict:
    dry = "--dry-run" in args
    force = "--force" in args
    retry_rework = "--retry-rework" in args
    slot_arg = None
    if "--slot" in args:
        i = args.index("--slot")
        if i + 1 < len(args):
            slot_arg = args[i + 1]
    if dry:
        return cmd_dry_run(["--limit", "6"])

    now = now_msk()

    # устаревшая метка капчи не должна блокировать очередь
    try:
        _st = load_json(CAPTCHA_STATE, {})
        if str(_st.get("state") or "") == WAITING and not captcha_on_screen():
            atomic_write_json(CAPTCHA_STATE, {"state": "idle", "state_ru": "ожиданий нет"})
            print("метка капчи была устаревшей (капчи на экране нет) — снял")
    except Exception:  # noqa: BLE001
        pass

    # анти-спам: не чаще одной публикации в MIN_GAP_MINUTES
    if not force:
        last = last_published_at()
        if last is not None:
            gap = (now - last).total_seconds() / 60.0
            if gap < MIN_GAP_MINUTES:
                print("пауза: прошло %.0f мин из %d — следующая позже" % (gap, MIN_GAP_MINUTES))
                return {"status": "throttled"}

    if slot_arg:
        if slot_arg == "now":
            when = now
            force = True
        elif slot_arg in SLOT_LABELS:
            hh, mm = slot_arg.split(":")
            when = dt.datetime.combine(now.date(), dt.time(int(hh), int(mm)), tzinfo=MSK)
        else:
            print("формат --slot: HH:MM из %s" % ", ".join(SLOT_LABELS))
            return {"status": "bad_slot"}
        force = True
    else:
        when = slot_for_now(now)
        if when is None:
            nxt = next_slot_times(now, 1)
            print("сейчас %s — вне окна публикации. Ближайший слот: %s"
                  % (now.strftime("%d.%m %H:%M МСК"),
                     slot_label(nxt[0]) if nxt else "нет"))
            print("Публикация не выполнялась. Проверить план: --dry-run")
            return {"status": "outside_slot"}

    if captcha_waiting():
        st = load_captcha_state()
        pend = st.get("pubid")
        if pend:
            t = tab()
            pub, _, _ = get_publication(t, pend)
            if pub_status(pub) == "published":
                row = find_row(pend) or {"pubid": pend, "title": st.get("title") or "",
                                         "chars": 0}
                log("капча уже подтверждена, материал %s опубликован — фиксирую" % pend)
                return finalize_success(t, row, st.get("slot") or "", source="auto-detect")
        print("капча ждёт подтверждения (pubid %s). Сначала: "
              "python scripts/dzen_publish_api.py resume" % pend)
        return {"status": "blocked_captcha", "waiting": pend}

    if not force:
        _cd = captcha_cooldown_left()
        if _cd > 0:
            print("пауза после капчи: ещё %.0f мин — Дзен не трогаем" % _cd)
            return {"status": "captcha_cooldown", "left_min": round(_cd)}

    if slot_used(when) and not force:
        used = slot_used(when)
        print("слот %s уже отработан: %s (%s). Выход."
              % (slot_label(when), used.get("pubid"), used.get("status")))
        return {"status": "slot_used", "slot": slot_key(when), **used}

    t = tab()
    rd = check_rustdesk()
    atomic_write_json(REMOTE_STATE, {"ok": rd["ok"], "checked_at": iso_now(), "info": rd})
    print(rustdesk_summary(rd))
    if not rd["ok"]:
        notify_remote_down(rd)
        return {"status": "remote_down", "rustdesk": rd}

    skipped: list[tuple[dict, str]] = []
    _trend_slot = slot_label(when) in TREND_SLOTS
    if _trend_slot:
        print("трендовый слот %s — сначала берём материал с тегом trend" % slot_label(when))
    row, fresh = pick_next(t, retry_rework=retry_rework, skipped=skipped,
                           prefer_trend=_trend_slot)
    notify_rework(fresh)
    if skipped:
        log("исключено из очереди по статусу: %s" % ", ".join(
            "%s (%s)" % (r.get("pubid"), reason_text(reason)) for r, reason in skipped[:6]))
    if not row:
        print("готовых к публикации материалов нет — все ушли в rework.json")
        return {"status": "empty", "rework": len(fresh), "skipped": len(skipped)}

    print("\nслот %s -> %s | %s" % (slot_label(when), row.get("pubid"),
                                    row.get("title")))
    print("режим выпуска:", publish_mode())
    res = publish_item(t, row, slot=slot_key(when))
    if res.get("status") == "published":
        mark_slot(when, row.get("pubid"), "published", url=res.get("url"))
    elif res.get("status") == "waiting_captcha":
        mark_slot(when, row.get("pubid"), "waiting_captcha")
    elif res.get("status") == "rework":
        notify_rework([(row, res.get("problems") or [])])
    log("итог слота %s: %s" % (slot_label(when), res.get("status")))
    print("\nитог: %s%s" % (res.get("status"),
                            (" | " + str(res.get("url"))) if res.get("url") else ""))
    return res


def cmd_schedule(args: list[str]) -> dict:
    """Отложенная публикация: `schedule --at "YYYY-MM-DD HH:MM" [--pubid ID]`.

    Формат тела (delayedPublicationFlagState="on" + requestedPublishTime в виде
    "2026-11-30T06:00:32.000Z") снят с живого запроса Студии —
    scripts/dzen_capture_schedule.py, результат в shots/schedule-capture.json.
    """
    if "--at" not in args:
        raise SystemExit('нужно --at "YYYY-MM-DD HH:MM" (МСК)')
    at_raw = args[args.index("--at") + 1]
    try:
        when = parse_at(at_raw)
    except SystemExit:
        raise
    now = now_msk()
    if when <= now + dt.timedelta(minutes=2):
        raise SystemExit("--at должно быть в будущем (сейчас %s)" % now.strftime("%d.%m %H:%M"))

    pubid = args[args.index("--pubid") + 1] if "--pubid" in args else ""
    t = tab()
    t.bring_to_front()
    ensure_origin(t)

    rd = check_rustdesk()
    atomic_write_json(REMOTE_STATE, {"ok": rd["ok"], "checked_at": iso_now(), "info": rd})
    if not rd["ok"]:
        notify_remote_down(rd)
        return {"status": "remote_down", "rustdesk": rd}

    live = fetch_live_published(t)
    if pubid:
        row = find_row(pubid)
        if not row:
            raise SystemExit("нет такого pubid в очереди: " + pubid)
    else:
        row, fresh = pick_next(t)
        notify_rework(fresh)
        if not row:
            print("нет готовых материалов для отложенной публикации")
            return {"status": "empty"}

    pubid = row.get("pubid") or ""
    problems = check_item(row, live)
    if problems:
        record_rework(row, problems, source="schedule")
        print("НА ДОРАБОТКУ %s: %s" % (pubid, "; ".join(problems)))
        return {"status": "rework", "pubid": pubid, "problems": problems}

    # гейт обложки (та же проверка, что и при обычной публикации)
    gate = ensure_cover_verified(t, row, pubid)
    if not gate["ok"]:
        record_rework(row, ["обложка не подтверждена: " + "; ".join(gate["problems"])],
                      source="schedule-cover-gate")
        print("гейт обложки не пройден:", "; ".join(gate["problems"]))
        notify("⛔ <b>Отложенная публикация отменена: нет обложки</b>\n\n«%s»\n%s"
               % (escape_html(row.get("title") or ""),
                  "\n".join("• " + escape_html(p[:150]) for p in gate["problems"][:3])),
               gate["evidence"].get("shot") or None)
        return {"status": "rework", "pubid": pubid, "problems": gate["problems"]}

    pub, _, kind = get_publication(t, pubid)
    if not pub:
        return {"status": "error", "pubid": pubid, "detail": "нет публикации: " + kind}
    tags = parse_tags(row.get("tags") or "")
    fp = load_fp(t)
    body = build_body(pub, tags, fp, when, gate["cover"])
    print("отложенная публикация %s -> %s %s" % (pubid, when.strftime("%d.%m"), slot_label(when)))
    print("  requestedPublishTime =", body.get("requestedPublishTime"),
          "| delayedPublicationFlagState =", body.get("delayedPublicationFlagState"))

    res = api(t, "POST", PUBLISH_PATH + "?publisherId=" + CHANNEL_ID, body)
    (SHOTS / ("schedule-response-%s.json" % pubid)).write_text(
        json.dumps(res, ensure_ascii=False, indent=1)[:200000], encoding="utf-8")
    if is_captcha_api_response(res):
        return pause_on_captcha(t, row, ["ответ API: captcha-required-error"],
                                link=captcha_link_from_response(res),
                                slot=slot_key(when))
    if res.get("status") != 200:
        return {"status": "error", "pubid": pubid,
                "detail": "schedule: %s %s" % (res.get("status"), str(res.get("body"))[:300])}

    time.sleep(3)
    after, _, _ = get_publication(t, pubid)
    status = pub_status(after)
    private = ((after or {}).get("privateData") or {})
    scheduled_at = private.get("requestedPublishTime") or private.get("publishTime")
    ok = status not in ("published", "missing", "")
    mark_slot(when, pubid, "scheduled" if ok else status)
    SAVE_SCHEDULED(pubid, {"pubid": pubid, "title": row.get("title"),
                           "at": slot_key(when), "status": status,
                           "cover": gate.get("cover_file"), "url": ""})
    shot = screenshot(t, "scheduled-%s-%s.png"
                      % (now_msk().strftime("%Y%m%d-%H%M%S"), pubid[:8]))
    remaining = queue_remaining()
    notify(("🗓 <b>Материал поставлен в отложенные</b>\n\n«%s»\nКогда: <b>%s МСК</b>\n"
            "Статус в студии: <code>%s</code>\nОбложка: <code>%s</code>\n\n"
            "Остаток очереди: <b>%d</b>") % (
        escape_html(row.get("title") or ""), slot_label(when), status or "?",
        gate.get("cover_file") or "?", remaining["left"]),
        str(shot) if shot else None)
    return {"status": status, "pubid": pubid, "at": slot_key(when),
            "requestedPublishTime": body.get("requestedPublishTime"),
            "cover": gate.get("cover_file"), "screenshot": str(shot) if shot else "",
            "remaining": remaining}


def parse_at(text: str) -> dt.datetime:
    """Разбор --at: "YYYY-MM-DD HH:MM" (МСК) или ISO."""
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d.%m.%Y %H:%M"):
        try:
            return dt.datetime.strptime(text, fmt).replace(tzinfo=MSK)
        except ValueError:
            continue
    raise SystemExit('формат --at: "YYYY-MM-DD HH:MM" (МСК), получено: %r' % text)


def SAVE_SCHEDULED(pubid: str, entry: dict) -> None:
    data = load_json(MAN / "scheduled.json", {})
    if not isinstance(data, dict):
        data = {}
    data[pubid] = dict(entry, saved_at=iso_now())
    atomic_write_json(MAN / "scheduled.json", data)


def cmd_resume(args: list[str]) -> dict:
    st = load_captcha_state()
    pubid = None
    if "--pubid" in args:
        i = args.index("--pubid")
        if i + 1 < len(args):
            pubid = args[i + 1]
    pubid = pubid or st.get("pubid")
    if not pubid:
        print("нет ожидающей капчи (dzen-manual/captcha_state.json) — resume не нужен")
        return {"status": "no_pending"}
    row = find_row(pubid) or {"pubid": pubid, "title": st.get("title") or "",
                              "chars": 0, "cover": ""}
    print("повторный захват капчи для %s — «%s»" % (pubid, row.get("title")))
    print("старая капча недействительна: получаю свежую")

    t = tab()
    rd = check_rustdesk()
    atomic_write_json(REMOTE_STATE, {"ok": rd["ok"], "checked_at": iso_now(), "info": rd})
    print(rustdesk_summary(rd))
    if not rd["ok"]:
        notify_remote_down(rd)
        return {"status": "remote_down", "rustdesk": rd}

    pub, _, kind = get_publication(t, pubid)
    if pub_status(pub) == "published":
        log("материал %s уже опубликован — фиксирую успех" % pubid)
        return finalize_success(t, row, st.get("slot") or "", source="resume")

    resume_count = int(st.get("resume_count") or 0) + 1
    res = surface_captcha_dialog(t, row)
    if res.get("status") == "published":
        return finalize_success(t, row, st.get("slot") or "", source="resume")
    if res.get("status") == "captcha":
        cap = res.get("cap") or {}
        signals = (cap.get("signals") or []) + ["свежая капча (resume #%d)" % resume_count]
        out = pause_on_captcha(t, row, signals, link=res.get("link") or "",
                               shot=res.get("shot"), slot=st.get("slot") or "",
                               resume_count=resume_count)
        log("resume #%d: отправлено новое уведомление, ожидание без таймаута" % resume_count)
        return out
    print("капча не появилась и публикация не подтверждена: %s" % res.get("status"))
    return {"status": "unknown", "detail": res}


def cmd_watch(args: list[str]) -> None:
    """Ждёт подтверждения капчи владельцем. Без таймаута."""
    st = load_captcha_state()
    pubid = st.get("pubid")
    if st.get("state") != WAITING or not pubid:
        print("нет ожидающей капчи — следить не за чем")
        return
    row = find_row(pubid) or {"pubid": pubid, "title": st.get("title") or ""}
    print("слежу за %s без таймаута (Ctrl+C — выход)" % pubid, flush=True)
    t = tab()
    last = ""
    while True:
        try:
            cap = detect_captcha(t)
            if not cap["captcha"]:
                pub, _, _ = get_publication(t, pubid)
                if pub_status(pub) == "published":
                    print("капча подтверждена, материал опубликован — фиксирую", flush=True)
                    finalize_success(t, row, st.get("slot") or "", source="watch")
                    return
                msg = "капча ушла, но публикации пока нет — запустите resume"
                if msg != last:
                    print(msg, flush=True)
                    last = msg
            else:
                msg = "капча на экране: " + ", ".join(cap["signals"][:2])
                if msg != last:
                    print(msg, flush=True)
                    last = msg
        except KeyboardInterrupt:
            print("остановлено владельцем", flush=True)
            return
        except Exception as exc:
            print("ошибка опроса: %s" % exc, flush=True)
        time.sleep(15)


def cmd_one(args: list[str]) -> dict:
    positional = [a for a in args if not a.startswith("--")]
    if not positional:
        raise SystemExit("нужен pubid")
    pubid = positional[0]
    row = find_row(pubid) or {"pubid": pubid, "title": "", "chars": 0,
                              "cover": "", "tags": "", "priority": 9}
    tags_arg = None
    delay = None
    for i, a in enumerate(args):
        if a == "--tags" and i + 1 < len(args):
            tags_arg = args[i + 1]
        if a == "--delay" and i + 1 < len(args):
            delay = dt.datetime.fromisoformat(args[i + 1])
    tags = parse_tags(tags_arg) if tags_arg is not None else None
    t = tab()
    res = publish_item(t, row, tags=tags, delay=delay)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:2000])
    return res


def cmd_queue(args: list[str]) -> dict:
    positional = [a for a in args if not a.startswith("--")]
    count = int(positional[0]) if positional else 1
    t = tab()
    done = 0
    print("ручной режим: до %d материалов подряд (слоты не соблюдаются)" % count)
    while done < count:
        if captcha_waiting():
            print("капча ждёт подтверждения — стоп")
            break
        row, fresh = pick_next(t)
        notify_rework(fresh)
        if not row:
            print("готовых материалов нет")
            break
        print("[%d/%d] %s | %s" % (done + 1, count, row.get("pubid"),
                                   row.get("title")))
        res = publish_item(t, row)
        if res.get("status") != "published":
            print("  стоп: %s" % res.get("status"))
            if res.get("status") == "rework":
                notify_rework([(row, res.get("problems") or [])])
            break
        done += 1
        # небольшая пауза между публикациями в ручном режиме, как будто публикуем вручную
        time.sleep(random.uniform(90.0, 240.0))
    print("итого опубликовано:", done)
    return {"published": done}


def cmd_preview(args: list[str]) -> None:
    positional = [a for a in args if not a.startswith("--")]
    if not positional:
        raise SystemExit("нужен pubid")
    t = tab()
    pub, _, kind = get_publication(t, positional[0])
    if not pub:
        print("публикация не получена:", kind)
        return
    fp = load_fp()
    body = build_body(pub, parse_tags(""), fp, None)
    body["articleContent"] = (str((body.get("articleContent") or {}).get("contentState"))[:100]
                              + "...")
    body["fp"] = fp[:40] + "..."
    print(json.dumps(body, ensure_ascii=False, indent=1)[:3000])


def cmd_status(args: list[str]) -> None:
    positional = [a for a in args if not a.startswith("--")]
    if not positional:
        raise SystemExit("нужен pubid")
    t = tab()
    pub, res, kind = get_publication(t, positional[0])
    if not pub:
        print("нет публикации:", kind, str(res.get("body"))[:200])
        return
    pd = pub.get("privateData") or {}
    img = ((pub.get("content") or {}).get("preview") or {}).get("image") or {}
    print(json.dumps({"id": pub["id"], "status": pd.get("status"),
                      "draftStatus": pd.get("draftStatus"),
                      "hasPublished": pd.get("hasPublished"),
                      "tags": pub.get("tags"), "cover": bool(img.get("id"))},
                     ensure_ascii=False, indent=1))


# --- main --------------------------------------------------------------------
def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0]
    rest = args[1:]
    try:
        if cmd in ("check", "state"):
            cmd_check()
        elif cmd in ("dry-run", "dryrun", "plan"):
            cmd_dry_run(rest)
        elif cmd == "publish":
            cmd_publish(rest)
        elif cmd == "schedule":
            cmd_schedule(rest)
        elif cmd == "resume":
            cmd_resume(rest)
        elif cmd == "watch":
            cmd_watch(rest)
        elif cmd == "one":
            cmd_one(rest)
        elif cmd == "queue":
            cmd_queue(rest)
        elif cmd == "preview":
            cmd_preview(rest)
        elif cmd == "status":
            cmd_status(rest)
        else:
            print(__doc__)
            raise SystemExit("неизвестная команда: " + cmd)
    except KeyboardInterrupt:
        print("остановлено")
    except SystemExit:
        raise
    except Exception:
        log("ОШИБКА:\n" + traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
