#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Создаёт черновики Дзена из готовых статей сайта и заводит их в очередь.

    python scripts/dzen_create_from_site.py --dry gta-6-glitchi-i-bagi
    python scripts/dzen_create_from_site.py --all
    python scripts/dzen_create_from_site.py --all --limit 3
    python scripts/dzen_create_from_site.py --use-draft 6b14b4b9... gta-6-glitchi-i-bagi

Зачем: на сайте 14 статей, которые ещё не публиковались в Дзене. Ручное
пересоздание их в редакторе — часы работы; скрипт делает то же через
Студию: создаёт пустой черновик (кнопка «Создать» → «Написать статью»),
заливает заголовок, подзаголовок, тело (Draft.js contentState с
подзаголовками, списками, жирным и ссылками-источниками), прикрепляет
обложку из static/covers и проверяет результат по API.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import re
import string
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402
import dzen_match as dm  # noqa: E402
import dzen_publish_api as m  # noqa: E402

DRAFTS_PAGE = m.DRAFTS_PAGE
EDIT_RE = re.compile(r"/profile/editor/id/[0-9a-f]+/([0-9a-f]{24})/edit")

BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def block_key() -> str:
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(5))


def parse_inline(line: str, entities: dict) -> tuple[str, list, list]:
    """Текст + inlineStyleRanges BOLD + entityRanges LINK для одной строки."""
    styles: list[dict] = []
    ranges: list[dict] = []
    out = ""
    pos = 0
    # идём по ближайшему вхождению ссылки/жирного
    while pos < len(line):
        mlink = LINK_RE.search(line, pos)
        mbold = BOLD_RE.search(line, pos)
        cand = [x for x in (mlink, mbold) if x]
        if not cand:
            out += line[pos:]
            break
        nxt = min(cand, key=lambda x: x.start())
        out += line[pos:nxt.start()]
        if nxt is mlink:
            label, href = nxt.group(1), nxt.group(2).strip()
            # Дзен валидирует entityMap целиком и отклоняет относительные href.
            if href.startswith("/") and not href.startswith("//"):
                href = "https://ponjatno-pro.ru" + href
            key = str(len(entities))
            entities[key] = {
                "type": "LINK", "mutability": "MUTABLE",
                "data": {"href": href, "rel": "nofollow noopener", "target": "_blank",
                         "url": href},
            }
            # внутри подписи ссылки может быть жирный — оставляем как есть
            lpos = len(out)
            out += label
            ranges.append({"offset": lpos, "length": len(label), "key": int(key)})
        else:
            chunk = nxt.group(1)
            spos = len(out)
            out += chunk
            styles.append({"offset": spos, "length": len(chunk), "style": "BOLD"})
        pos = nxt.end()
    return out, styles, ranges


def md_to_state(body: str) -> dict:
    blocks: list[dict] = []
    entities: dict = {}
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("|---") or re.match(r"^\|[\s:|-]+\|$", line):
            continue
        m_img = re.match(r"^!\[(.*?)\]\(([^)\s]+)\)$", line)
        if m_img:
            blocks.append({
                "key": block_key(), "text": m_img.group(1).strip(),
                "type": "image-pending", "depth": 0,
                "inlineStyleRanges": [], "entityRanges": [],
                "data": {"src": m_img.group(2)},
            })
            continue
        typ = "unstyled"
        if line.startswith("### "):
            typ, line = "header-three", line[4:]
        elif line.startswith("## "):
            typ, line = "header-two", line[3:]
        elif line.startswith("# "):
            typ, line = "header-two", line[2:]
        elif line.startswith("- ") or line.startswith("* "):
            typ, line = "unordered-list-item", line[2:]
        elif re.match(r"^\d+[.)]\s+", line):
            typ, line = "ordered-list-item", re.sub(r"^\d+[.)]\s+", "", line)
        elif line.startswith("|"):
            # таблицу в plain-блоки: полоски убираем, разделитель уже отброшен
            cells = [c.strip() for c in line.strip("|").split("|")]
            line = " · ".join(c for c in cells if c)
        elif line.startswith("> "):
            line = line[2:]
        text, styles, ranges = parse_inline(line, entities)
        if not text.strip():
            continue
        blocks.append({
            "key": block_key(), "text": text, "type": typ, "depth": 0,
            "inlineStyleRanges": styles, "entityRanges": ranges,
            "data": {},
        })
    cta = ("Подпишитесь на канал «Понятно про» — здесь разбираем ЖКХ, налоги, работу "
           "и технику простыми словами. Поставьте лайк и напишите в комментариях, "
           "как у вас: на самые частые вопросы отвечаем отдельным разбором.")
    if not any(cta[:30] in (b.get("text") or "") for b in blocks):
        blocks.append({"key": block_key(), "text": cta, "type": "unstyled", "depth": 0,
                       "inlineStyleRanges": [], "entityRanges": [], "data": {}})
    return {"blocks": blocks, "entityMap": entities}


def state_text(state: dict) -> str:
    return "\n".join(b.get("text") or "" for b in state.get("blocks") or [])


def parse_md(path: Path) -> tuple[dict, str]:
    txt = path.read_text(encoding="utf-8", errors="replace")
    fm = dm.parse_front(txt)
    body = txt.split("---", 2)[2] if txt.startswith("---") else txt
    return fm, body


def create_empty_draft(t: cdp.Tab) -> str:
    """Клик «Создать» → «Написать статью»; возвращает pubid нового черновика."""
    last_err = ""
    for attempt in range(3):
        t.bring_to_front()
        t.goto(DRAFTS_PAGE, wait=6)
        # важно: wait_js должен получить скаляр (boolean), а не DOM-узел:
        # returnByValue у узла даёт пустое значение и условие всегда ложно
        if not t.wait_js("!!document.querySelector('[data-testid=add-publication-button]')", 30):
            last_err = "нет кнопки «Создать» (страница не догрузилась)"
            time.sleep(2)
            continue
        t.js("(() => { const b = document.querySelector('[data-testid=\"add-publication-button\"]');"
             " b.scrollIntoView({block: 'center'}); b.click(); return 'clicked'; })()")
        time.sleep(1.8)
        clicked = t.js("(() => {"
                       " const el = [...document.querySelectorAll('label')]"
                       "   .find(e => (e.innerText || '').trim() === 'Написать статью');"
                       " if (!el) return 'no-label';"
                       " el.click(); return 'ok'; })()")
        if clicked != "ok":
            last_err = "меню «Создать» без пункта «Написать статью»"
            # повторный клик по кнопке — меню могло закрыться
            t.js("(() => { const b = document.querySelector('[data-testid=\"add-publication-button\"]');"
                 " if (b) b.click(); return 'reclicked'; })()")
            time.sleep(1.5)
            continue
        deadline = time.time() + 30
        while time.time() < deadline:
            url = str(t.js("location.href") or "")
            found = EDIT_RE.search(url)
            if found:
                time.sleep(1.5)  # дать редактору сохранить пустой черновик
                return found.group(1)
            time.sleep(0.7)
        last_err = "редактор не открылся: " + str(t.js("location.href"))
    raise RuntimeError("не удалось создать черновик: " + last_err)


def api_captcha(t: cdp.Tab, res: dict, row: dict) -> bool:
    if not m.is_captcha_api_response(res):
        return False
    m.pause_on_captcha(t, row, ["ответ API: captcha-required-error"],
                       link=m.captcha_link_from_response(res))
    return True


JS_UPLOAD = r"""(async () => {
  const pid = %s;
  const csrf = window._csrfToken || '';
  const bin = atob(%s);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  const blob = new Blob([arr], {type: 'image/jpeg'});
  const fd = new FormData();
  fd.append('image', blob, 'cover.jpg');
  const r = await fetch('/editor-api/v2/add-image?publicationId=' + pid, {
    method: 'POST', body: fd, credentials: 'include',
    headers: {'x-csrf-token': csrf}});
  return JSON.stringify({status: r.status, body: (await r.text()).slice(0, 100000)});
})()"""

EDITOR_TPL = "https://dzen.ru/profile/editor/id/%s/%s/edit"


def upload_cover(t: cdp.Tab, pubid: str, cover_path: Path) -> dict | None:
    """Загружает картинку в публикацию через add-image (multipart, поле image)."""
    import base64
    b64 = base64.b64encode(cover_path.read_bytes()).decode("ascii")
    raw = t.js(JS_UPLOAD % (json.dumps(pubid), json.dumps(b64)))
    try:
        res = json.loads(raw or "{}")
    except ValueError:
        return None
    if res.get("status") != 200:
        return None
    try:
        return json.loads(res.get("body") or "{}")
    except ValueError:
        return None


def set_cover_from_body(t: cdp.Tab, pubid: str, img: dict) -> bool:
    """Обложка Дзена — первая картинка тела.

    Сервер не принимает preview.image напрямую: редактор при сохранении сам
    подставляет первую картинку из previewImages. Поэтому: (1) ставим
    atomic:image первым блоком и сохраняем тело, (2) перезагружаем редактор,
    (3) открываем панель «Публикация» — это триггерит сохранение, после
    которого preview.image появляется в данных публикации.
    """
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        return False
    cs = json.loads(((pub.get("content") or {}).get("articleContent") or {})
                    .get("contentState") or "{}")
    blocks = cs.get("blocks") or []
    first = blocks[0] if blocks else {}
    first_img = ((first.get("data") or {}).get("image") or {}) if isinstance(first, dict) else {}
    # Обложка Дзена — первая картинка тела. Если в статье уже есть свои
    # картинки (инфографика, фото), их нельзя оставлять первыми: иначе
    # preview.image возьмёт инфографику вместо обложки.
    if not (first.get("type") == "atomic:image" and first_img.get("id") == img.get("id")):
        blocks.insert(0, {"key": block_key(), "text": "", "type": "atomic:image",
                          "depth": 0, "inlineStyleRanges": [], "entityRanges": [],
                          "data": {"image": img}})
        cs["blocks"] = blocks
        preview = ((pub.get("content") or {}).get("preview") or {})
        res = m.update_content(t, pubid, pub, preview=preview, content_state=cs)
        if res.get("status") != 200:
            return False

    # перезагрузка: редактор разбирает картинки тела в previewImages
    t.goto(EDITOR_TPL % (m.CHANNEL_ID, pubid), wait=8)
    t.js("(() => { const b = document.querySelector('[data-testid=article-publish-btn]');"
         " if (b) { b.click(); return 1; } return 0; })()")
    deadline = time.time() + 25
    while time.time() < deadline:
        time.sleep(1.5)
        pub2, _, _ = m.get_publication(t, pubid)
        cover = (((pub2 or {}).get("content") or {}).get("preview") or {}).get("image") or {}
        if cover.get("id") == img.get("id"):
            return True
    # Если в статье уже были картинки, Дзен мог закрепить в preview.image
    # инфографику вместо обложки. Тогда записываем обложку напрямую —
    # этот путь работает даже когда preview.image уже не пустой.
    pub2, _, _ = m.get_publication(t, pubid)
    if pub2:
        m.set_preview_cover(t, pubid, pub2, img)
        pub3, _, _ = m.get_publication(t, pubid)
        cover = (((pub3 or {}).get("content") or {}).get("preview") or {}).get("image") or {}
        return cover.get("id") == img.get("id")
    return False


def fill_draft(t: cdp.Tab, pubid: str, row: dict, fm: dict, state: dict) -> dict:
    """Заливает заголовок, сниппет, тело и обложку. Возвращает {ok, problems}."""
    problems: list[str] = []
    title = row["title"]
    desc = (fm.get("description") or "").strip()
    pub, res, kind = m.get_publication(t, pubid)
    if not pub:
        return {"ok": False, "problems": ["пустой черновик не найден: " + kind]}

    # 1а) картинки из тела: загрузить и превратить в atomic:image
    blocks = state.get("blocks") or []
    fixed = []
    for b in blocks:
        if b.get("type") == "image-pending":
            src = (b.get("data") or {}).get("src", "")
            alt = (b.get("text") or "").strip()
            up = None
            if src.startswith("/static/"):
                img_path = ROOT / src.lstrip("/")
                if img_path.exists():
                    up = upload_cover(t, pubid, img_path)
            if up and up.get("id"):
                fixed.append({"key": block_key(), "text": "", "type": "atomic:image",
                              "depth": 0, "inlineStyleRanges": [], "entityRanges": [],
                              "data": {"image": up}})
            else:
                fixed.append({"key": block_key(), "text": ("[Фото: " + alt + "]") if alt else "[Фото]",
                              "type": "unstyled", "depth": 0,
                              "inlineStyleRanges": [], "entityRanges": [], "data": {}})
        else:
            fixed.append(b)
    state["blocks"] = fixed

    # 1) тело + заголовок + подзаголовок (+ теги через tagsInput из строки очереди)
    save = m.update_content(t, pubid, pub, preview={"title": title, "snippet": desc},
                            content_state=state)
    if api_captcha(t, save, row):
        return {"ok": False, "problems": ["капча при сохранении черновика"],
                "captcha": True}
    if save.get("status") != 200:
        return {"ok": False, "problems": ["сохранение: %s %s" % (
            save.get("status"), str(save.get("body"))[:200])]}

    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        return {"ok": False, "problems": ["черновик пропал после сохранения: " + kind]}
    preview = ((pub.get("content") or {}).get("preview") or {})
    got_title = (preview.get("title") or "").strip()
    if got_title != title:
        problems.append("заголовок не сохранился: %r" % got_title[:60])
    cs = ((pub.get("content") or {}).get("articleContent") or {}).get("contentState")
    try:
        live_state = json.loads(cs or "{}")
    except ValueError:
        live_state = {}
    live_chars = len(state_text(live_state))
    if live_chars < m.MIN_TEXT_CHARS:
        problems.append("тело не сохранилось: %d зн." % live_chars)

    time.sleep(random.uniform(4.0, 9.0))  # пауза перед загрузкой обложки — как при ручной вёрстке

    # 2) обложка: загрузка add-image → atomic:image первым блоком → reload → save
    cover_name = (fm.get("cover") or "").strip()
    cover_path = m.COVERS / cover_name
    cover_id = ""
    if not cover_path.exists():
        problems.append("нет обложки в static/covers: %r" % cover_name)
    else:
        img = upload_cover(t, pubid, cover_path)
        if not img or not img.get("id"):
            problems.append("обложка не загрузилась через add-image")
        elif not set_cover_from_body(t, pubid, img):
            # ещё одна попытка: повторная перезагрузка и сохранение
            if not set_cover_from_body(t, pubid, img):
                # проверка с задержкой: обложка иногда появляется не сразу
                time.sleep(4)
                pub_chk, _, _ = m.get_publication(t, pubid)
                cimg = ((((pub_chk or {}).get("content") or {}).get("preview") or {})
                        .get("image") or {})
                if cimg.get("id") == img.get("id"):
                    cover_id = img["id"]
                else:
                    problems.append("обложка не закрепилась как preview.image")
            else:
                cover_id = img["id"]
        else:
            cover_id = img["id"]
    if cover_id:
        pub3, _, _ = m.get_publication(t, pubid)
        cdn = m.cover_cdn_ok(t, ((((pub3 or {}).get("content") or {}).get("preview") or {})
                                 .get("image") or {}))
        if not cdn.get("ok"):
            problems.append("обложка не отдаётся CDN: %s" % (cdn.get("reason") or cdn.get("url")))
    return {"ok": not problems, "problems": problems, "chars": live_chars,
            "cover_id": cover_id, "version": pub.get("version", 0)}


def queue_row(pubid: str, fm: dict, path: Path, chars: int, cover_id: str) -> dict:
    rubric = path.parent.name
    return {
        "pubid": pubid,
        "title": fm.get("title", "").strip().strip('"'),
        "chars": chars,
        "cover_id": cover_id,
        "draft_tags": [],
        "article": str(path.relative_to(ROOT)),
        "slug": fm.get("slug") or path.stem,
        "tags": fm.get("tags", ""),
        "cover": fm.get("cover", ""),
        "rubric": rubric,
        "priority": dm.RUBRIC_PRIORITY.get(rubric, 9),
    }


def upsert_card(pubid: str, row: dict, fm: dict, state: dict, text: str) -> None:
    cards = m.load_drafts()
    cards[pubid] = {
        "pubid": pubid, "title": row["title"],
        "snippet": (fm.get("description") or "")[:300],
        "blocks": len(state.get("blocks") or []), "chars": len(text),
        "cover_id": row.get("cover_id"), "cover_name": row.get("cover"),
        "tags": [x.strip() for x in (row.get("tags") or "").split(",") if x.strip()],
        "status": "draft", "draft_status": "has-unpublished-changes",
        "has_published": False, "text": text,
    }
    m.DRAFTS.write_text(json.dumps(list(cards.values()), ensure_ascii=False, indent=1),
                        encoding="utf-8")


def add_to_queue(row: dict) -> None:
    rows = m.load_queue()
    rows = [r for r in rows if r.get("pubid") != row["pubid"]]
    rows.append(row)
    m.save_queue(rows)


def remove_from_queue(pubid: str) -> None:
    rows = [r for r in m.load_queue() if r.get("pubid") != pubid]
    m.save_queue(rows)


def main() -> None:
    args = sys.argv[1:]
    dry = "--dry" in args
    force = "--force" in args
    all_articles = "--all" in args
    limit = None
    if "--limit" in args:
        limit = int(args[args.index("--limit") + 1])
    use_draft = ""
    if "--use-draft" in args:
        use_draft = args[args.index("--use-draft") + 1]
    names = [a for a in args if not a.startswith("--")
             and (a not in ("--limit",) or False)]
    # отфильтровать значения опций
    skip_next = False
    slugs = []
    for i, a in enumerate(args):
        if skip_next:
            skip_next = False
            continue
        if a in ("--limit", "--use-draft"):
            skip_next = True
            continue
        if a.startswith("--"):
            continue
        slugs.append(a)

    articles = dm.load_articles()
    by_slug = {a["slug"]: a for a in articles}
    by_stem = {Path(a["path"]).stem: a for a in articles}
    if all_articles:
        targets = [by_slug[s] for s in ALL_ORDER if s in by_slug]
        missing = [s for s in ALL_ORDER if s not in by_slug]
        if missing:
            print("нет статьи по slug:", ", ".join(missing))
    else:
        targets = []
        for s in slugs:
            a = by_slug.get(s) or by_stem.get(s)
            if not a:
                raise SystemExit("нет статьи: " + s)
            targets.append(a)
    if limit:
        targets = targets[:limit]
    if not targets:
        raise SystemExit("нечего создавать: укажите slug или --all")

    live = json.loads(m.LIVE_CACHE.read_text(encoding="utf-8")).get("items") or []
    queue = m.load_queue()
    queued = {r.get("pubid") for r in queue}
    queued_titles = [r.get("title") or "" for r in queue]

    plan = []
    for a in targets:
        path = ROOT / a["path"]
        fm, body = parse_md(path)
        title = (fm.get("title") or a["title"]).strip().strip('"')
        # подписной CTA: в Дзене нет сайтового блока подписки, добавляем в текст
        if "подпис" not in body.lower() and (fm.get("kind") or "").strip() != "note":
            body = body.rstrip() + (
                "\n\n**Подпишитесь на канал «Понятно про»** — каждый день разбираем "
                "ЖКХ, деньги и быт: что изменилось, кто платит и как проверить. "
                "Напишите в комментариях, как у вас, — на самые частые вопросы "
                "отвечаем отдельным разбором."
            )
        # серия: 2 ссылки на соседние материалы рубрики, чтобы подписчик читал дальше
        if (fm.get("kind") or "").strip() != "note" and "Читайте также" not in body:
            _rub = path.parent.name
            _cand = []
            for _p in (ROOT / "content" / _rub).glob("*.md"):
                if _p.stem == path.stem:
                    continue
                _ft = _p.read_text(encoding="utf-8", errors="replace")
                _ffm = _ft.split("---")[1] if _ft.startswith("---") else ""
                if "kind: note" in _ffm:
                    continue
                _m = re.search(r"^title:\s*(.+)$", _ffm, re.M)
                if _m:
                    _cand.append((_p.stat().st_mtime, _m.group(1).strip(), _p.stem))
            _cand.sort(reverse=True)
            if _cand:
                _links = ["- [%s](https://ponjatno-pro.ru/%s/%s/)" % (ttl, _rub, sl) for _, ttl, sl in _cand[:2]]
                body = body.rstrip() + "\n\n**Читайте также:**\n" + "\n".join(_links)
        if (fm.get("kind") or "").strip() == "note" and not force:
            print("%-36s заметка — в Дзен не отправляем (формат уходит в rework)" % a["slug"])
            continue
        state = md_to_state(body)
        text = state_text(state)
        problems = []
        dup = m.find_duplicate(title, live)
        if dup and not force:
            problems.append("дубль с опубликованным: «%s»" % (dup.get("title") or "")[:70])
        if not force:
            for qt in queued_titles:
                if m.similar_titles(title, qt):
                    problems.append("уже в очереди: «%s»" % qt[:70])
                    break
        cover = (fm.get("cover") or "").strip()
        if not cover or not (m.COVERS / cover).exists():
            problems.append("нет обложки в static/covers: %r" % cover)
        if len(text) < m.MIN_TEXT_CHARS:
            problems.append("текст короче %d зн." % m.MIN_TEXT_CHARS)
        if not desc_ok(fm):
            problems.append("нет description (сниппет)")
        print("%-36s %5d зн. блоков=%3d %s" % (
            a["slug"], len(text), len(state["blocks"]),
            "OK" if not problems else "ПРОБЛЕМА: " + "; ".join(problems)))
        plan.append((a, path, fm, state, text, problems))

    bad = [p for p in plan if p[5]]
    if bad:
        for a, path, fm, state, text, problems in bad:
            row = queue_row(use_draft or "pending:" + a["slug"], fm, path, len(text), "")
            m.record_rework(row, problems, source="create-from-site")
        print("\nв rework:", len(bad))
    good = [p for p in plan if not p[5]]
    if dry:
        print("dry-run: создать черновиков:", len(good))
        return

    t = m.tab()
    created = 0
    for a, path, fm, state, text, _ in good:
        row = queue_row("", fm, path, len(text), "")
        reuse = use_draft if (use_draft and created == 0) else ""
        try:
            pubid = reuse or create_empty_draft(t)
        except Exception as exc:  # noqa: BLE001
            print("!! не создан черновик %s: %s" % (a["slug"], exc))
            m.record_rework(dict(row, title=row["title"]),
                            ["не удалось создать черновик: %s" % exc],
                            source="create-from-site")
            continue
        row["pubid"] = pubid
        add_to_queue(row)  # до сохранения: update_content берёт теги из строки очереди
        res = fill_draft(t, pubid, row, fm, state)
        if not res.get("ok"):
            print("!! %s (%s): %s" % (a["slug"], pubid, "; ".join(res["problems"])))
            m.record_rework(row, res["problems"], source="create-from-site-fill")
            if res.get("captcha"):
                print("капча — останавливаюсь, требуется подтверждение владельца")
                return
            continue
        row["chars"] = res["chars"]
        row["cover_id"] = res["cover_id"]
        add_to_queue(row)
        m.clear_rework(pubid)
        upsert_card(pubid, row, fm, state, text)
        created += 1
        print("создан %s | %s | %d зн. | обложка=%s" % (
            a["slug"], pubid, res["chars"], res["cover_id"] or "НЕТ"))
        m.log("черновик из статьи сайта: %s | %s | %s" % (pubid, a["slug"], row["title"]))
        time.sleep(random.uniform(30.0, 75.0))  # пауза между черновиками, как будто верстаем вручную
    print("создано черновиков:", created)


def desc_ok(fm: dict) -> bool:
    return len((fm.get("description") or "").strip()) >= 40


# 14 статей сайта, которых нет в Дзене: сначала игры, потом зима, потом вечнозелёные
ALL_ORDER = [
    "gta-6-glitchi-i-bagi",
    "gta-6-kak-zarabotat-dengi",
    "gta-6-ogrableniya-podgotovka",
    "gta-6-oruzhie-i-snaryazhenie",
    "gta-6-paskhalki-sekrety",
    "gta-6-slozhnye-missii",
    "gta-6-ufo-paranormalnoe",
    "novogodnij-bjudzhet-instrukciya",
    "dacha-zimoj-7-del",
    "kak-vybrat-mastera-dlya-remonta",
    "poverka-schetchikov-bez-pereplat",
    "udalennaya-rabota-7-voprosov",
    "zapros-k-nejroseti-iz-5-blokov",
    "kak-vybrat-igru-na-vyhodnye-zametka",
]
ALL_SLUGS = set(ALL_ORDER)

if __name__ == "__main__":
    main()
