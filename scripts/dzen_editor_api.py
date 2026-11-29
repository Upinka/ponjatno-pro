#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Клиент внутреннего API редактора Дзена (через fetch в контексте страницы).

    python scripts/dzen_editor_api.py get <path> [out.json]
    python scripts/dzen_editor_api.py post <path> [body.json|@file] [out.json]
    python scripts/dzen_editor_api.py put  <path> [body.json|@file] [out.json]
    python scripts/dzen_editor_api.py pub  <pubid>          — краткая карточка публикации
    python scripts/dzen_editor_api.py drafts                 — список черновиков с заголовками
    python scripts/dzen_editor_api.py search <regex>         — поиск путей API в JS-бандлах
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
BASE = "https://dzen.ru"


def editor_tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t: dict) -> int:
        url = t.get("url") or ""
        if "dzen.ru/profile/editor" in url:
            return 0
        if "dzen.ru" in url:
            return 1
        if url.startswith("about:"):
            return 9
        return 5

    pages.sort(key=score)
    chosen = pages[0]
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


FETCH_JS = """(async () => {
  const method = %s, path = %s, body = %s;
  const opts = {method, credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken, 'content-type': 'application/json'}};
  if (body !== null) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  const txt = await r.text();
  return JSON.stringify({status: r.status, body: txt.slice(0, 200000)});
})()"""


def call(t: cdp.Tab, method: str, path: str, body=None) -> dict:
    raw = t.js(FETCH_JS % (json.dumps(method), json.dumps(path), json.dumps(body)))
    if not raw:
        return {"status": 0, "body": ""}
    return json.loads(raw)


def summarize_pub(pub: dict) -> dict:
    content = pub.get("content") or {}
    art = content.get("articleContent") or {}
    state_raw = art.get("contentState") or "{}"
    try:
        blocks = json.loads(state_raw).get("blocks", [])
    except Exception:
        blocks = []
    title = ""
    for b in blocks:
        if b.get("type") in ("header-one", "unstyled") and (b.get("text") or "").strip():
            title = b["text"].strip()
            break
    text = "\n".join(b.get("text", "") for b in blocks)
    return {
        "id": pub.get("id"),
        "type": content.get("type"),
        "title": title[:150],
        "blocks": len(blocks),
        "chars": len(text),
        "images": len(json.dumps(art).split('"images"')) - 1,
        "cover": art.get("cover") or art.get("coverImage") or pub.get("cover"),
        "tags": pub.get("tags") or art.get("tags"),
        "status": pub.get("status") or pub.get("state"),
        "publishDate": pub.get("publishDate") or pub.get("publishedAt"),
        "raw_keys": sorted(pub.keys()),
    }


def list_drafts(t: cdp.Tab) -> list[dict]:
    res = call(t, "GET", "/editor-api/v2/publisher/%s/publications?state=draft&limit=100" % CHANNEL_ID)
    if res["status"] != 200:
        print("ошибка списка:", res["status"], res["body"][:300])
        return []
    data = json.loads(res["body"])
    items = data.get("publications") or data.get("items") or []
    return items


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0]
    t = editor_tab()

    if cmd == "get":
        res = call(t, "GET", args[1])
        out = args[2] if len(args) > 2 else None
        if out:
            Path(out).write_text(res["body"], encoding="utf-8")
            print("status", res["status"], "->", out, len(res["body"]), "байт")
        else:
            print(res["status"], res["body"][:3000])
        return

    if cmd in ("post", "put"):
        path = args[1]
        body = None
        if len(args) > 2 and not args[2].endswith(".json"):
            body = json.loads(args[2])
        elif len(args) > 2:
            body = json.loads(Path(args[2]).read_text(encoding="utf-8"))
        res = call(t, cmd.upper(), path, body)
        out = args[3] if len(args) > 3 else None
        if out:
            Path(out).write_text(res["body"], encoding="utf-8")
            print("status", res["status"], "->", out)
        else:
            print(res["status"], res["body"][:3000])
        return

    if cmd == "pub":
        pubid = args[1]
        res = call(t, "GET", "/editor-api/v2/publisher/%s/publication/%s" % (CHANNEL_ID, pubid))
        if res["status"] != 200:
            print(res["status"], res["body"][:500])
            return
        data = json.loads(res["body"])
        pubs = data.get("publications") or []
        for p in pubs:
            print(json.dumps(summarize_pub(p), ensure_ascii=False, indent=1))
        return

    if cmd == "drafts":
        items = list_drafts(t)
        print("черновиков:", len(items))
        for p in items:
            s = summarize_pub(p)
            print("%-26s %2d блоков %5d зн. cover=%-3s %s" % (
                s["id"], s["blocks"], s["chars"], "да" if s["cover"] else "НЕТ", s["title"][:80]))
        return

    if cmd == "search":
        pattern = args[1]
        scripts = t.js("JSON.stringify([...document.querySelectorAll('script[src]')]"
                       ".map(s=>s.src).filter(u=>u.indexOf('dzen.ru')>=0))")
        urls = json.loads(scripts or "[]")
        print("скриптов:", len(urls))
        found = set()
        for u in urls[:20]:
            raw = t.js("(async()=>{const r=await fetch(%s);const t=await r.text();"
                       "const m=t.match(/%s/g)||[];return JSON.stringify({len:t.length,hits:m.slice(0,40)})})()"
                       % (json.dumps(u), pattern))
            try:
                info = json.loads(raw or "{}")
            except Exception:
                continue
            if info.get("hits"):
                print(u, "размер", info.get("len"))
                for h in info["hits"]:
                    found.add(h)
        for f in sorted(found):
            print(" ", f)
        return

    raise SystemExit("неизвестная команда")


if __name__ == "__main__":
    main()
