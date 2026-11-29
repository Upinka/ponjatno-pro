#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор карточек черновиков Дзена через editor API (без открытия редактора).

    python scripts/dzen_queue.py collect      — собрать dzen-manual/drafts.json
    python scripts/dzen_queue.py show         — распечатать таблицу
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"
DRAFTS_PAGE = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"
OUT = ROOT / "dzen-manual" / "drafts.json"

FETCH_JS = """(async () => {
  const r = await fetch(%s, {credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken}});
  const t = await r.text();
  return JSON.stringify({status: r.status, body: t});
})()"""


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        if "dzen.ru/profile/editor" in u:
            return 0
        if "dzen.ru" in u:
            return 1
        return 9 if u.startswith("about:") else 5

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def api_get(t: cdp.Tab, path: str) -> tuple[int, str]:
    raw = t.js(FETCH_JS % json.dumps(path))
    d = json.loads(raw or "{}")
    return d.get("status", 0), d.get("body", "")


def card(t: cdp.Tab, pubid: str) -> dict | None:
    status, body = api_get(t, "/editor-api/v2/publisher/%s/publication/%s" % (CHANNEL_ID, pubid))
    if status != 200:
        return None
    data = json.loads(body)
    pubs = data.get("publications") or []
    if not pubs:
        return None
    p = pubs[0]
    art = (p.get("content") or {}).get("articleContent") or {}
    try:
        blocks = json.loads(art.get("contentState") or "{}").get("blocks", [])
    except Exception:
        blocks = []
    text = "\n".join(b.get("text", "") for b in blocks)
    preview = (p.get("content") or {}).get("preview") or {}
    img = preview.get("image") or {}
    pd = p.get("privateData") or {}
    return {
        "pubid": p.get("id"),
        "type": (p.get("content") or {}).get("type"),
        "title": (preview.get("title") or "").strip(),
        "snippet": (preview.get("snippet") or "").strip()[:300],
        "blocks": len(blocks),
        "chars": len(text),
        "cover_id": img.get("id"),
        "cover_name": img.get("imageName"),
        "tags": p.get("tags") or pd.get("tags") or [],
        "embedded_tags": p.get("embeddedTags") or pd.get("embeddedTags") or [],
        "status": pd.get("status"),
        "draft_status": pd.get("draftStatus"),
        "has_changes": pd.get("hasChanges"),
        "has_published": pd.get("hasPublished"),
        "version": p.get("version"),
        "mod_time": (p.get("content") or {}).get("modTime"),
        "text": text,
        "images_in_content": json.dumps(art).count('"imageId"'),
        "item_id": p.get("itemId"),
        "publisher_item_id": p.get("publisherItemId"),
    }


def collect() -> None:
    t = tab()
    t.goto(DRAFTS_PAGE, wait=5)
    raw = t.js("JSON.stringify([...document.querySelectorAll('a')]"
               ".map(a=>a.getAttribute('href')||'').filter(h=>/\\/edit$/.test(h)))")
    links = json.loads(raw or "[]")
    pubids = [re.search(r"/([0-9a-f]{20,})/edit$", h).group(1) for h in links]
    print("черновиков в списке:", len(pubids))
    cards = []
    for i, pid in enumerate(pubids, 1):
        c = card(t, pid)
        if c is None:
            print("  %2d %s — не читается" % (i, pid))
            continue
        cards.append(c)
        print("  %2d %s %5d зн. cover=%s tags=%d | %s" % (
            i, pid, c["chars"], "да" if c["cover_id"] else "НЕТ", len(c["tags"]), c["title"][:60]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cards, ensure_ascii=False, indent=1), encoding="utf-8")
    print("сохранено:", OUT, len(cards))


def show() -> None:
    cards = json.loads(OUT.read_text(encoding="utf-8"))
    for i, c in enumerate(cards, 1):
        print("%2d %-26s %5d зн. cover=%-3s tags=%-2d %s" % (
            i, c["pubid"], c["chars"], "да" if c["cover_id"] else "НЕТ",
            len(c["tags"]), c["title"][:70]))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "collect"
    if cmd == "collect":
        collect()
    elif cmd == "show":
        show()
    else:
        raise SystemExit("команды: collect | show")


if __name__ == "__main__":
    main()
