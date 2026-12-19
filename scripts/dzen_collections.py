#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Подборки (коллекции) Дзена: список, создание, раскладка публикаций.

Внутри Дзена подборки называются suites. Эндпоинты найдены в бандле
editor-author-studio-publications-lazy-chunk.modern.bundle.js и проверены
живыми запросами из контекста страницы Студии (fetch + x-csrf-token):

    GET    /api/publishers/<publisherId>/suites/?take=N&skip=0
           список подборок: suiteId, name, description, image, publicationCount
    POST   /api/publishers/<publisherId>/suites
           создать: {name, description, publicationIds: [], image}
           image ОБЯЗАТЕЛЕН (без него сервер отвечает NullPointerException)
    POST   /api/publishers/<publisherId>/suites/image
           обложка: multipart/form-data, поле "image" (файл)
    PUT    /api/suites/<suiteId>
           обновить: {suite: {name?, description?, image?},
                      publicationIdsToAdd?: [pubid], publicationIdsToRemove?: [pubid]}
    GET    /editor-api/v3/publications?publisherId=<id>&state=published&limit=N
           публикации канала + блоки suites и publicationSuiteSets
           (publicationSuiteSets: publicationId -> [suiteIds], т.е. кто в какой подборке)

Команды:

    python scripts/dzen_collections.py list
    python scripts/dzen_collections.py create "Название" [--rubric SLUG] [--desc TEXT] [--no-image]
    python scripts/dzen_collections.py ensure [--dry-run] [--update-desc]
    python scripts/dzen_collections.py assign <pubid> [--rubric SLUG] [--suite NAME] [--title TEXT] [--dry-run]
    python scripts/dzen_collections.py sort-all [--dry-run] [--limit N]
    python scripts/dzen_collections.py rename <suiteId> "Название" [--desc TEXT]
    python scripts/dzen_collections.py image <suiteId> --rubric SLUG

Все запросы пишутся в shots/collections-capture.json (тела запросов/ответов).
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"
STUDIO_URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"
MAN = ROOT / "dzen-manual"
CONTENT = ROOT / "content"
ICONS_PNG = ROOT / "icons" / "png"
LOGS = ROOT / "logs"
SHOTS = ROOT / "shots"
CAPTURE_FILE = SHOTS / "collections-capture.json"
LOG_FILE = LOGS / "collections.log"

# slug рубрики -> (название подборки, описание, имя файла иконки)
RUBRICS: dict[str, tuple[str, str, str]] = {
    "rabota-i-dohod": (
        "Работа и доход",
        "Как проверить идею заработка, посчитать стоимость своего часа и назвать цену "
        "так, чтобы не работать в убыток. Разборы с цифрами и формулами.",
        "rabota-i-dohod",
    ),
    "ii-instrumenty": (
        "Нейросети и ИИ",
        "Что модели реально умеют, где уверенно ошибаются и как проверить ответ до того, "
        "как на него понадеяться. Без магии и без паники.",
        "ii-instrumenty",
    ),
    "dom-i-byt": (
        "Дом и быт",
        "Квитанция ЖКХ, поверка счётчиков, выбор мастера и ремонт своими руками: "
        "где переплачивают чаще всего и как этого избежать.",
        "dom-i-byt",
    ),
    "karta-i-put": (
        "Авто и путь",
        "Машина, дорога и поездки: что проверить до морозов, как выбрать автосервис "
        "и не переплатить за лишнее.",
        "karta-i-put",
    ),
    "igry": (
        "Игры",
        "Во что играть и когда выходить: релизы, разборы и практичные заметки "
        "без спойлеров. GTA 6 и не только.",
        "igry",
    ),
    "muzyka": (
        "Музыка",
        "Как выбрать наушники, собрать плейлист для работы и слушать музыку легально, "
        "не переплачивая за подписки.",
        "muzyka",
    ),
    "novosti": (
        "Новости",
        "Что изменилось сегодня: законы, тарифы, выплаты и правила. Только свежее и проверяемое.",
        "novosti",
    ),
    "novyj-god": (
        "Новый год",
        "Новогодний стол, подарки, гирлянды и бюджет: что приготовить, что подарить "
        "и как встретить праздник без долгов и хлопот.",
        "novyj-god",
    ),
}
RUBRIC_ORDER = ["rabota-i-dohod", "ii-instrumenty", "dom-i-byt",
                "karta-i-put", "igry", "muzyka", "novyj-god", "novosti"]

# запасной определитель рубрики по заголовку, если файла в content/ нет
KEYWORDS: dict[str, tuple[str, ...]] = {
    "rabota-i-dohod": ("заработ", "зарплат", "подработ", "фриланс", "цена за услуг",
                       "час работы", "заказ", "самозанят", "выгор", "преми", "бюджет"),
    "ii-instrumenty": ("нейросет", "искусственн", "промпт", "запрос к", "модели", "ии ",
                       "chatgpt", "gpt", "генерац"),
    "dom-i-byt": ("жкх", "квитанц", "счётчик", "счетчик", "смесител", "ремонт", "уборк",
                  "документ", "папк", "дач", "мастер"),
    "karta-i-put": ("машин", "шин", "мороз", "поездк", "осаго", "каско", "автосервис",
                    "двигател", "бензин", "дорог", "авто"),
    "igry": ("gta", "игр", "rockstar", "патч", "релиз", "гейм", "консол"),
    "muzyka": ("музык", "наушник", "плейлист", "винил", "трек", "звук"),
}

FETCH_JS = """(async () => {
  const method = %s, path = %s, body = %s;
  const opts = {method: method, credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken || '',
              'content-type': 'application/json'}};
  if (body !== null) opts.body = body;
  let r, txt;
  try { r = await fetch(path, opts); txt = await r.text(); }
  catch (e) { return JSON.stringify({status: -1, body: '', error: String(e)}); }
  return JSON.stringify({status: r.status, body: txt.slice(0, 400000)});
})()"""

UPLOAD_JS = """(async () => {
  const b64 = %s, name = %s;
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  const fd = new FormData();
  fd.append('image', new File([arr], name, {type: 'image/png'}));
  let r, txt;
  try {
    r = await fetch(%s, {method: 'POST', credentials: 'same-origin',
      headers: {'x-csrf-token': window._csrfToken || ''}, body: fd});
    txt = await r.text();
  } catch (e) { return JSON.stringify({status: -1, body: '', error: String(e)}); }
  return JSON.stringify({status: r.status, body: txt.slice(0, 100000)});
})()"""


# --- мелочи ------------------------------------------------------------------
def log(message: str, quiet: bool = False) -> None:
    line = "%s %s" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), message)
    if not quiet:
        print(line)
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def norm(text: str) -> str:
    """Нормализация названия: регистр, ё, пробелы, пунктуация."""
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    text = text.replace("ё", "е")
    text = re.sub(r"[^\w\s]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


ENDPOINTS_DOC = [
    {"method": "GET", "path": "/api/publishers/<publisherId>/suites/?take=N&skip=0",
     "purpose": "список подборок канала (suiteId, name, description, image, publicationCount)",
     "headers": {"x-csrf-token": "window._csrfToken"}},
    {"method": "POST", "path": "/api/publishers/<publisherId>/suites",
     "purpose": "создать подборку",
     "body": {"name": "string", "description": "string",
              "publicationIds": ["<pubid>"], "image": "<объект из /suites/image>"},
     "note": "image обязателен: без него сервер отвечает 200 + NullPointerException"},
    {"method": "POST", "path": "/api/publishers/<publisherId>/suites/image",
     "purpose": "загрузить обложку подборки",
     "body": "multipart/form-data, поле image = файл PNG",
     "note": "возвращает объект image (namespace zen-logos), его и надо передать в create"},
    {"method": "PUT", "path": "/api/suites/<suiteId>",
     "purpose": "правка подборки и состава",
     "body": {"suite": {"name": "?", "description": "?", "image": "?"},
              "publicationIdsToAdd": ["<pubid>"], "publicationIdsToRemove": ["<pubid>"]},
     "note": "повторное добавление уже имеющейся публикации = 200 + "
             "DataIntegrityViolationException; для нас это «уже в подборке»"},
    {"method": "GET",
     "path": "/editor-api/v3/publications?publisherId=<id>&state=published&limit=N",
     "purpose": "публикации канала + suites + publicationSuiteSets "
                "(publicationId -> [suiteIds]): кто в какой подборке",
     "headers": {"x-csrf-token": "window._csrfToken"}},
    {"method": "PUBLIC", "path": "https://dzen.ru/suite/<suiteId>",
     "purpose": "публичная страница подборки (проверка, что материалы видны читателю)"},
    {"method": "UI", "path": "Студия → Публикации → «...» у публикации → "
                             "«Добавить в подборку» → «Новая подборка»",
     "purpose": "интерфейсный путь; внутри формы название + описание + обложка, "
                "кнопка «Добавить в подборку» активна только после загрузки обложки"},
]


def capture(entry: dict) -> None:
    """Дописывает обмен в shots/collections-capture.json (эндпоинты + тела)."""
    try:
        data: dict = {}
        if CAPTURE_FILE.exists():
            try:
                loaded = json.loads(CAPTURE_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
                elif isinstance(loaded, list):      # старый формат — просто список обменов
                    data = {"exchanges": loaded}
            except Exception:
                data = {}
        data["description"] = ("Перехват внутренних запросов Дзена для подборок (suites): "
                               "найденные эндпоинты и реальные тела запросов/ответов.")
        data["endpoints"] = ENDPOINTS_DOC
        exchanges = data.get("exchanges") or []
        exchanges.append(entry)
        data["exchanges"] = exchanges[-80:]
        data["updated_at"] = _ts()
        CAPTURE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CAPTURE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    except Exception:
        pass


# --- браузер и API -----------------------------------------------------------
def get_tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    if not pages:
        raise SystemExit("нет открытых вкладок Chrome с --remote-debugging-port=9222")

    def score(t: dict) -> int:
        url = t.get("url") or ""
        if "dzen.ru/profile/editor" in url:
            return 0
        if "dzen.ru" in url:
            return 1
        return 9 if url.startswith("about:") else 5

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"], timeout=180)


def ensure_token(t: cdp.Tab) -> bool:
    """fetch к /api работает только со страницы Студии (нужен window._csrfToken)."""
    try:
        if t.wait_js("!!window._csrfToken", timeout=3):
            return True
        t.goto(STUDIO_URL, wait=5)
        return bool(t.wait_js("!!window._csrfToken", timeout=20))
    except Exception as exc:
        log("не удалось получить csrf-токен: %s" % exc)
        return False


def api(t: cdp.Tab, method: str, path: str, payload=None, quiet: bool = True) -> dict:
    """Запрос к внутреннему API из контекста страницы.

    Тело отправляется ASCII-JSON (\\uXXXX): сервер разбирает его как JSON и
    кириллица не зависит от того, угадали ли мы charset в заголовке.
    """
    body_text = json.dumps(payload, ensure_ascii=True) if payload is not None else None
    js_body = json.dumps(body_text) if body_text is not None else "null"
    expr = FETCH_JS % (json.dumps(method), json.dumps(path), js_body)
    try:
        raw = t.js(expr)
    except Exception as exc:
        out = {"status": 0, "body": "", "error": str(exc)}
        capture({"ts": _ts(), "method": method, "path": path, "request": payload,
                 "status": 0, "response": str(exc)[:2000]})
        return out
    try:
        res = json.loads(raw or "{}")
    except Exception:
        res = {"status": 0, "body": str(raw)[:400]}
    capture({"ts": _ts(), "method": method, "path": path, "request": payload,
             "status": res.get("status"), "response": str(res.get("body") or "")[:2000]})
    if not quiet:
        log("%-5s %s -> %s" % (method, path, res.get("status")))
    return res


def _ts() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def api_json(t: cdp.Tab, method: str, path: str, payload=None) -> tuple[int, object]:
    res = api(t, method, path, payload)
    body = res.get("body") or ""
    try:
        return int(res.get("status") or 0), json.loads(body) if body else {}
    except Exception:
        return int(res.get("status") or 0), {}


# --- подборки ----------------------------------------------------------------
def list_suites(t: cdp.Tab) -> list[dict]:
    """Все подборки канала. suitesCount больше take — догружаем страницами."""
    out: list[dict] = []
    skip = 0
    take = 100
    for _ in range(10):
        status, data = api_json(t, "GET", "/api/publishers/%s/suites/?take=%d&skip=%d"
                                % (CHANNEL_ID, take, skip))
        if status != 200 or not isinstance(data, dict):
            log("список подборок не получен: status=%s %s"
                % (status, (str(data)[:200])))
            break
        suites = data.get("suites") or []
        out.extend(suites)
        total = int(data.get("suitesCount") or 0)
        if len(out) >= total or not suites:
            break
        skip += take
    return out


def find_suite(suites: list[dict], name: str) -> dict | None:
    want = norm(name)
    for suite in suites:
        if norm(suite.get("name")) == want:
            return suite
    return None


def suite_name_for_rubric(rubric: str) -> str | None:
    entry = RUBRICS.get(rubric)
    return entry[0] if entry else None


def upload_image(t: cdp.Tab, png: Path) -> dict | None:
    """POST /api/publishers/<id>/suites/image — обложка подборки."""
    if not png.exists():
        log("нет файла иконки: %s" % png)
        return None
    b64 = base64.b64encode(png.read_bytes()).decode("ascii")
    expr = UPLOAD_JS % (json.dumps(b64), json.dumps(png.name),
                        json.dumps("/api/publishers/%s/suites/image" % CHANNEL_ID))
    try:
        res = json.loads(t.js(expr) or "{}")
    except Exception as exc:
        log("загрузка обложки не удалась: %s" % exc)
        return None
    capture({"ts": _ts(), "method": "POST(upload)",
             "path": "/api/publishers/%s/suites/image" % CHANNEL_ID,
             "request": {"multipart": "image=%s (%d байт)" % (png.name, png.stat().st_size)},
             "status": res.get("status"), "response": str(res.get("body") or "")[:2000]})
    if int(res.get("status") or 0) != 200:
        log("загрузка обложки: status=%s %s" % (res.get("status"),
                                                str(res.get("body"))[:200]))
        return None
    try:
        return json.loads(res.get("body") or "{}")
    except Exception:
        return None


def create_suite(t: cdp.Tab, name: str, description: str, rubric: str | None = None,
                 image: dict | None = None, pubids: list[str] | None = None,
                 dry_run: bool = False) -> dict | None:
    """POST /api/publishers/<id>/suites. image обязателен для сервера."""
    if not name or not name.strip():
        log("пустое название подборки")
        return None
    if len(name) > 80:
        log("название длиннее 80 знаков: %r" % name)
        return None
    if image is None and rubric:
        icon = RUBRICS.get(rubric, (None, None, rubric))[2]
        image = upload_image(t, ICONS_PNG / ("%s-512.png" % icon))
    if image is None:
        suites = list_suites(t)
        image = (suites[0].get("image") if suites else None)
        if image:
            log("обложка не задана — переиспользую обложку «%s»" % suites[0].get("name"))
    if image is None:
        log("создать подборку нельзя: сервер требует image "
            "(без него отвечает NullPointerException)")
        return None
    payload = {"name": name, "description": description or "",
               "publicationIds": pubids or [], "image": image}
    if dry_run:
        log("[dry-run] POST /api/publishers/%s/suites %s"
            % (CHANNEL_ID, json.dumps({k: payload[k] for k in ("name", "description",
                                                              "publicationIds")},
                                      ensure_ascii=False)))
        return {"dry_run": True, "name": name}
    status, data = api_json(t, "POST", "/api/publishers/%s/suites" % CHANNEL_ID, payload)
    if status != 200 or not isinstance(data, dict) or not data.get("suiteId"):
        log("подборка «%s» не создана: status=%s %s"
            % (name, status, json.dumps(data, ensure_ascii=False)[:300]))
        return None
    log("создана подборка «%s» (%s)" % (data.get("name"), data.get("suiteId")))
    return data


def _is_duplicate(data) -> bool:
    """Повторное добавление уже имеющейся публикации сервер отдаёт как
    status=200 + {"type":"internal-error","message":"...DataIntegrityViolation..."}.
    Для нас это «материал уже в подборке», а не ошибка."""
    text = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
    return "DataIntegrityViolation" in text or "Duplicate" in text


def update_suite(t: cdp.Tab, suite_id: str, suite: dict | None = None,
                 add: list[str] | None = None, remove: list[str] | None = None,
                 dry_run: bool = False, allow_duplicate: bool = False) -> tuple[bool, dict]:
    """PUT /api/suites/<suiteId> — правка названия/описания и состава."""
    payload: dict = {}
    if suite:
        payload["suite"] = suite
    if add:
        payload["publicationIdsToAdd"] = add
    if remove:
        payload["publicationIdsToRemove"] = remove
    if not payload:
        return False, {}
    if dry_run:
        log("[dry-run] PUT /api/suites/%s %s"
            % (suite_id, json.dumps(payload, ensure_ascii=False)))
        return True, {"dry_run": True}
    status, data = api_json(t, "PUT", "/api/suites/%s" % suite_id, payload)
    ok = status == 200 and isinstance(data, dict) and bool(data.get("suiteId"))
    if not ok and allow_duplicate and _is_duplicate(data):
        return True, {"already_in_suite": True, "suiteId": suite_id}
    if not ok:
        log("PUT /api/suites/%s не удался: status=%s %s"
            % (suite_id, status, json.dumps(data, ensure_ascii=False)[:300]))
    return ok, data if isinstance(data, dict) else {}


def add_to_suite(t: cdp.Tab, suite: dict, pubid: str,
                 dry_run: bool = False) -> tuple[bool, str]:
    """Добавить публикацию в подборку. Возвращает (получилось, пояснение)."""
    ok, data = update_suite(t, suite.get("suiteId") or "", add=[pubid],
                            dry_run=dry_run, allow_duplicate=True)
    if ok and (data or {}).get("already_in_suite"):
        return True, "уже в подборке"
    return ok, ""


# --- публикации и рубрики ----------------------------------------------------
def content_index() -> dict[str, str]:
    """norm(заголовок|slug) -> рубрика, по файлам content/<рубрика>/*.md."""
    index: dict[str, str] = {}
    if not CONTENT.exists():
        return index
    for path in sorted(CONTENT.glob("*/*.md")):
        rubric = path.parent.name
        if rubric not in RUBRICS:
            continue
        try:
            head = path.read_text(encoding="utf-8")[:1200]
        except Exception:
            continue
        title = ""
        slug = ""
        m = re.match(r"^---\s*\n(.*?)\n---", head, re.S)
        if m:
            for line in m.group(1).splitlines():
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                key = key.strip().lower()
                if key == "title":
                    title = value.strip().strip('"')
                elif key == "slug":
                    slug = value.strip().strip('"')
        if title:
            index[norm(title)] = rubric
        index[norm(slug or path.stem)] = rubric
    return index


def published_json_rubrics() -> dict[str, str]:
    """pubid -> рубрика по published.json (поле article = content/<рубрика>/...)."""
    out: dict[str, str] = {}
    path = MAN / "published.json"
    if not path.exists():
        return out
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return out
    for key, value in (data or {}).items():
        if key == "_deleted" or not isinstance(value, dict):
            continue
        article = str(value.get("article") or "").replace("\\", "/")
        parts = [p for p in article.split("/") if p]
        for part in parts:
            if part in RUBRICS:
                out[key] = part
                break
    return out


def detect_rubric(title: str, pubid: str = "", index: dict | None = None,
                  pub_map: dict | None = None) -> tuple[str | None, str]:
    """Рубрика публикации: published.json → title/slug из content/ → ключевые слова."""
    pub_map = pub_map if pub_map is not None else published_json_rubrics()
    if pubid and pubid in pub_map:
        return pub_map[pubid], "published.json"
    index = index if index is not None else content_index()
    key = norm(title)
    if key and key in index:
        return index[key], "заголовок из content/"
    if pubid and norm(pubid) in index:
        return index[pubid], "pubid"
    low = (title or "").casefold().replace("ё", "е")
    best: tuple[int, str] | None = None
    for rubric, words in KEYWORDS.items():
        hits = sum(1 for word in words if word in low)
        if hits and (best is None or hits > best[0]):
            best = (hits, rubric)
    if best:
        return best[1], "ключевые слова"
    return None, "не опознана"


def fetch_live(t: cdp.Tab, limit: int = 200) -> dict:
    """Публикации канала + текущая раскладка по подборкам."""
    status, data = api_json(
        t, "GET", "/editor-api/v3/publications?publisherId=%s&state=published&limit=%d"
        % (CHANNEL_ID, limit))
    if status != 200 or not isinstance(data, dict):
        log("список публикаций не получен: status=%s" % status)
        return {"publications": [], "suites": [], "membership": {}}
    pubs = [p for p in (data.get("publications") or [])
            if p.get("status") == "published" or p.get("isPublished")]
    membership: dict[str, list[str]] = {}
    for row in data.get("publicationSuiteSets") or []:
        pid = row.get("publicationId")
        if pid:
            membership[pid] = list(row.get("suiteIds") or [])
    return {"publications": pubs, "suites": data.get("suites") or [],
            "membership": membership}


def pub_title(pub: dict) -> str:
    content = pub.get("content") or {}
    preview = content.get("preview") or {}
    title = preview.get("title")
    if title:
        return str(title)
    art = content.get("articleContent") or {}
    try:
        blocks = json.loads(art.get("contentState") or "{}").get("blocks") or []
    except Exception:
        blocks = []
    for block in blocks:
        if block.get("type") in ("header-one", "unstyled") and (block.get("text") or "").strip():
            return block["text"].strip()
    return "(без заголовка)"


# --- команды -----------------------------------------------------------------
def cmd_list(args: list[str]) -> int:
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    print("Подборок на канале: %d\n" % len(suites))
    print("%-38s %-30s %s" % ("suiteId", "название", "материалов"))
    print("-" * 88)
    for suite in sorted(suites, key=lambda s: -int(s.get("publicationCount") or 0)):
        print("%-38s %-30s %s" % (suite.get("suiteId"), (suite.get("name") or "")[:30],
                                  suite.get("publicationCount")))
    for rubric in RUBRIC_ORDER:
        name = suite_name_for_rubric(rubric)
        if not find_suite(suites, name):
            print("\nнет подборки рубрики %s: «%s»" % (rubric, name))
    return 0


def cmd_create(args: list[str]) -> int:
    if not args:
        raise SystemExit('нужно название: create "Название" [--rubric SLUG]')
    name = args[0]
    rubric = arg(args, "--rubric")
    desc = arg(args, "--desc")
    if desc is None:
        desc = RUBRICS[rubric][1] if rubric in RUBRICS else ""
    dry = "--dry-run" in args
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    exist = find_suite(suites, name)
    if exist:
        log("подборка «%s» уже есть: %s (%s материалов)"
            % (exist.get("name"), exist.get("suiteId"), exist.get("publicationCount")))
        return 0
    image = None
    if "--no-image" not in args and not rubric:
        log("без --rubric обложка берётся из первой существующей подборки")
    made = create_suite(t, name, desc, rubric=rubric, image=image, dry_run=dry)
    if not made:
        return 1
    if not dry:
        log("готово")
    return 0


def cmd_ensure(args: list[str]) -> int:
    dry = "--dry-run" in args
    update_desc = "--update-desc" in args
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    log("подборок сейчас: %d" % len(suites))
    created = 0
    updated = 0
    ok = 0
    for rubric in RUBRIC_ORDER:
        name, desc, _icon = RUBRICS[rubric]
        found = find_suite(suites, name)
        if found:
            ok += 1
            log("есть: «%s» (%s материалов)" % (name, found.get("publicationCount")))
            if update_desc and norm(found.get("description")) != norm(desc):
                good, _ = update_suite(t, found["suiteId"],
                                       suite={"name": name, "description": desc}, dry_run=dry)
                if good:
                    updated += 1
                    log("  описание обновлено")
            continue
        made = create_suite(t, name, desc, rubric=rubric, dry_run=dry)
        if made:
            created += 1
        else:
            log("не удалось создать «%s»" % name)
    suites = list_suites(t)
    print("\nПодборки по рубрикам:")
    missing = 0
    state: dict = {"updated_at": _ts(), "channel_id": CHANNEL_ID, "rubrics": {}}
    for rubric in RUBRIC_ORDER:
        name = RUBRICS[rubric][0]
        found = find_suite(suites, name)
        if found:
            print("  ✅ %-18s %-38s материалов: %s"
                  % (name, found.get("suiteId"), found.get("publicationCount")))
            state["rubrics"][rubric] = {"name": name, "suite_id": found.get("suiteId"),
                                        "publication_count": found.get("publicationCount"),
                                        "url": "https://dzen.ru/suite/%s" % found.get("suiteId")}
        else:
            missing += 1
            print("  ❌ %-18s нет подборки" % name)
            state["rubrics"][rubric] = {"name": name, "suite_id": "", "publication_count": 0,
                                        "url": ""}
    if not dry:
        try:
            (MAN / "collections.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            log("состояние подборок -> dzen-manual/collections.json")
        except Exception as exc:
            log("не удалось записать dzen-manual/collections.json: %s" % exc)
    log("ensure: создано %d, обновлено %d, было %d, не хватает %d%s"
        % (created, updated, ok, missing, " (dry-run)" if dry else ""))
    return 0 if missing == 0 else 1


def cmd_assign(args: list[str]) -> int:
    if not args:
        raise SystemExit("нужен pubid: assign <pubid> [--rubric SLUG] [--suite NAME]")
    pubid = args[0]
    rubric = arg(args, "--rubric")
    suite_arg = arg(args, "--suite")
    title = arg(args, "--title") or ""
    dry = "--dry-run" in args
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    if suite_arg:
        suite = find_suite(suites, suite_arg)
    elif rubric:
        if rubric not in RUBRICS:
            log("неизвестная рубрика: %s (есть: %s)" % (rubric, ", ".join(RUBRIC_ORDER)))
            return 1
        suite = find_suite(suites, RUBRICS[rubric][0])
        if not suite:
            log("подборка рубрики «%s» не найдена — сначала ensure" % RUBRICS[rubric][0])
            return 1
    else:
        live = fetch_live(t)
        for pub in live["publications"]:
            if pub.get("id") == pubid:
                title = title or pub_title(pub)
                break
        rubric, how = detect_rubric(title, pubid)
        if not rubric:
            log("рубрика для %s (%s) не опознана — укажите --rubric" % (pubid, title[:60]))
            return 1
        log("рубрика %s (%s)" % (rubric, how))
        suite = find_suite(suites, RUBRICS[rubric][0])
        if not suite:
            log("подборка рубрики «%s» не найдена — сначала ensure" % RUBRICS[rubric][0])
            return 1
    if not suite:
        log("подборка не найдена")
        return 1
    good, note = add_to_suite(t, suite, pubid, dry_run=dry)
    if not good:
        log("публикация %s не добавлена в «%s»" % (pubid, suite.get("name")))
        return 1
    log("%s %s -> «%s»%s%s" % ("уже было:" if note else "добавлено:",
                               pubid, suite.get("name"),
                               " (%s)" % note if note else "",
                               " (dry-run)" if dry else ""))
    return 0


def cmd_sort_all(args: list[str]) -> int:
    dry = "--dry-run" in args
    limit = int(arg(args, "--limit") or 200)
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    by_name = {norm(s.get("name")): s for s in suites}
    live = fetch_live(t, limit=limit)
    pubs = live["publications"]
    if not pubs:
        log("нет опубликованных материалов для раскладки")
        return 1
    membership = live["membership"]
    index = content_index()
    pub_map = published_json_rubrics()
    log("опубликованных материалов: %d, подборок: %d" % (len(pubs), len(suites)))

    stats = {"added": 0, "already": 0, "no_suite": 0, "unknown": 0, "error": 0}
    per_rubric: dict[str, int] = {r: 0 for r in RUBRIC_ORDER}
    unknown: list[tuple[str, str]] = []
    problems: list[str] = []

    for pub in pubs:
        pubid = pub.get("id") or ""
        title = pub_title(pub)
        rubric, how = detect_rubric(title, pubid, index, pub_map)
        if not rubric:
            stats["unknown"] += 1
            unknown.append((pubid, title))
            continue
        name = RUBRICS[rubric][0]
        suite = by_name.get(norm(name))
        if not suite:
            stats["no_suite"] += 1
            problems.append("%s: нет подборки «%s» (ensure)" % (pubid, name))
            continue
        if suite["suiteId"] in (membership.get(pubid) or []):
            stats["already"] += 1
            continue
        good, note = add_to_suite(t, suite, pubid, dry_run=dry)
        if good:
            if note:
                stats["already"] += 1
                continue
            stats["added"] += 1
            per_rubric[rubric] += 1
            membership.setdefault(pubid, []).append(suite["suiteId"])
            log("  %-24s %-22s <- %s (%s)" % (pubid, name, title[:48], how))
        else:
            stats["error"] += 1
            problems.append("%s: ошибка добавления в «%s»" % (pubid, name))

    print("\n=== Отчёт раскладки%s ===" % (" (dry-run)" if dry else ""))
    for rubric in RUBRIC_ORDER:
        print("  %-18s разложено: %d" % (RUBRICS[rubric][0], per_rubric[rubric]))
    print("  ---")
    print("  добавлено:      %d" % stats["added"])
    print("  уже были:       %d" % stats["already"])
    print("  не опознано:    %d" % stats["unknown"])
    print("  нет подборки:   %d" % stats["no_suite"])
    print("  ошибок:         %d" % stats["error"])
    if unknown:
        print("\nНе опознаны (нет файла в content/ и нет ключевых слов):")
        for pubid, title in unknown:
            print("  %-24s %s" % (pubid, title[:70]))
    if problems:
        print("\nПроблемы:")
        for line in problems[:20]:
            print("  " + line)
    total_ok = stats["added"] + stats["already"]
    log("sort-all%s: разложено %d, уже было %d, не опознано %d, ошибок %d"
        % (" (dry-run)" if dry else "", stats["added"], stats["already"],
           stats["unknown"], stats["error"]))
    if not dry:
        suites = list_suites(t)
        print("\nСодержимое подборок:")
        for rubric in RUBRIC_ORDER:
            found = find_suite(suites, RUBRICS[rubric][0])
            print("  %-18s %s" % (RUBRICS[rubric][0],
                                  (found or {}).get("publicationCount") if found else "—"))
    return 0 if (stats["error"] == 0 and total_ok > 0) else 1


def cmd_rename(args: list[str]) -> int:
    if len(args) < 2:
        raise SystemExit('rename <suiteId> "Название" [--desc TEXT]')
    suite_id, name = args[0], args[1]
    desc = arg(args, "--desc")
    suite: dict = {"name": name}
    if desc is not None:
        suite["description"] = desc
    t = get_tab()
    if not ensure_token(t):
        return 2
    good, data = update_suite(t, suite_id, suite=suite, dry_run="--dry-run" in args)
    if good:
        log("подборка %s переименована: %s"
            % (suite_id, (data or {}).get("name") or name))
        return 0
    return 1


def cmd_image(args: list[str]) -> int:
    if not args:
        raise SystemExit("image <suiteId> --rubric SLUG")
    suite_id = args[0]
    rubric = arg(args, "--rubric")
    if rubric not in RUBRICS:
        raise SystemExit("нужен --rubric из: %s" % ", ".join(RUBRIC_ORDER))
    png = ICONS_PNG / ("%s-512.png" % RUBRICS[rubric][2])
    t = get_tab()
    if not ensure_token(t):
        return 2
    image = upload_image(t, png)
    if not image:
        return 1
    good, _ = update_suite(t, suite_id, suite={"image": image})
    log("обложка обновлена: %s <- %s" % (suite_id, png.name) if good else "не вышло")
    return 0 if good else 1


def cmd_remove(args: list[str]) -> int:
    if not args:
        raise SystemExit("нужен pubid: remove <pubid> --suite NAME|--rubric SLUG")
    pubid = args[0]
    rubric = arg(args, "--rubric")
    suite_arg = arg(args, "--suite")
    t = get_tab()
    if not ensure_token(t):
        return 2
    suites = list_suites(t)
    if suite_arg:
        suite = find_suite(suites, suite_arg)
    elif rubric in RUBRICS:
        suite = find_suite(suites, RUBRICS[rubric][0])
    else:
        raise SystemExit("укажите --suite NAME или --rubric SLUG")
    if not suite:
        log("подборка не найдена")
        return 1
    good, _ = update_suite(t, suite["suiteId"], remove=[pubid],
                           dry_run="--dry-run" in args)
    if good:
        log("убрано: %s из «%s»%s" % (pubid, suite.get("name"),
                                      " (dry-run)" if "--dry-run" in args else ""))
        return 0
    return 1


def arg(args: list[str], name: str) -> str | None:
    if name in args:
        idx = args.index(name)
        if idx + 1 < len(args):
            return args[idx + 1]
    return None


def assign_after_publish(t: cdp.Tab, pubid: str, row: dict,
                         quiet: bool = True) -> dict:
    """Точка входа для dzen_publish_api.py: разложить материал в подборку рубрики.

    Никогда не бросает исключений: подборка — не критичный шаг публикации.
    """
    result = {"ok": False, "reason": "", "suite": "", "rubric": ""}
    try:
        if not pubid:
            result["reason"] = "нет pubid"
            return result
        if not t.wait_js("!!window._csrfToken", timeout=5):
            if not ensure_token(t):
                result["reason"] = "нет csrf-токена в студии"
                log("подборка не обновлена: %s" % result["reason"], quiet)
                return result
        rubric = (row or {}).get("rubric") if isinstance(row, dict) else None
        if rubric not in RUBRICS:
            article = str((row or {}).get("article") or "").replace("\\", "/")
            for part in [p for p in article.split("/") if p]:
                if part in RUBRICS:
                    rubric = part
                    break
        if rubric not in RUBRICS:
            rubric, how = detect_rubric(str((row or {}).get("title") or ""), pubid)
        else:
            how = "row.article"
        if rubric not in RUBRICS:
            result["reason"] = "рубрика не опознана"
            log("подборка не обновлена: %s (%s)" % (result["reason"], pubid), quiet)
            return result
        result["rubric"] = rubric
        suites = list_suites(t)
        suite = find_suite(suites, RUBRICS[rubric][0])
        if not suite:
            result["reason"] = "нет подборки «%s» (нужен ensure)" % RUBRICS[rubric][0]
            log("подборка не обновлена: %s" % result["reason"], quiet)
            return result
        good, _ = update_suite(t, suite["suiteId"], add=[pubid], allow_duplicate=True)
        result["ok"] = good
        result["suite"] = suite.get("name") or ""
        if good:
            log("материал %s разложен в «%s» (%s)" % (pubid, result["suite"], how), quiet)
        else:
            result["reason"] = "PUT /api/suites вернул ошибку"
            log("подборка не обновлена: %s (%s)" % (result["reason"], pubid), quiet)
        return result
    except Exception as exc:  # подборки не должны ломать публикацию
        result["reason"] = "исключение: %s" % exc
        log("подборка не обновлена: %s (%s)" % (result["reason"], pubid), quiet)
        return result


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return
    command = argv[0]
    rest = [a for a in argv[1:]]
    handlers = {
        "list": cmd_list,
        "create": cmd_create,
        "ensure": cmd_ensure,
        "assign": cmd_assign,
        "sort-all": cmd_sort_all,
        "remove": cmd_remove,
        "rename": cmd_rename,
        "image": cmd_image,
    }
    if command not in handlers:
        raise SystemExit("неизвестная команда: %s\n\n%s" % (command, __doc__))
    raise SystemExit(handlers[command](rest) or 0)


if __name__ == "__main__":
    main()
