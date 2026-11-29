#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация черновиков Дзена через браузер (CDP).

    python scripts/dzen_drafts.py list           — список черновиков
    python scripts/dzen_drafts.py open <n>       — открыть черновик №n
    python scripts/dzen_drafts.py shot <имя>     — снимок текущей страницы
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

DRAFTS_URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"


def dzen_tab() -> cdp.Tab:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    preferred = [t for t in tabs if "dzen.ru/profile/editor" in (t.get("url") or "")]
    chosen = preferred[0] if preferred else (tabs[0] if tabs else None)
    if not chosen:
        raise SystemExit("нет вкладок Chrome")
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


def draft_links(tab: cdp.Tab) -> list[dict]:
    raw = tab.js("JSON.stringify([...document.querySelectorAll('a')]"
                 ".map(a=>({h:a.getAttribute('href')||'', t:(a.textContent||'').trim()}))"
                 ".filter(x=>/\\/edit$/.test(x.h)))")
    return json.loads(raw or "[]")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    command = args[0] if args else "list"
    tab = dzen_tab()

    if command == "list":
        tab.goto(DRAFTS_URL, wait=5)
        links = draft_links(tab)
        print("черновиков на странице:", len(links))
        for i, item in enumerate(links[:40], start=1):
            print("%2d. %s" % (i, item["h"]))
        return

    if command == "open":
        tab.goto(DRAFTS_URL, wait=5)
        links = draft_links(tab)
        index = int(args[1]) - 1
        url = "https://dzen.ru" + links[index]["h"]
        tab.goto(url, wait=6)
        print("открыл:", tab.js("location.href"))
        print("заголовок:", str(tab.js("document.body.innerText"))[:200].replace("\n", " | "))
        print("кнопки:", tab.js("JSON.stringify([...document.querySelectorAll('button')]"
                                ".map(b=>(b.textContent||'').trim()).filter(Boolean).slice(0,15))"))
        return

    if command == "shot":
        name = args[1] if len(args) > 1 else "dzen"
        print("снимок:", tab.shot(ROOT / "shots" / (name + ".png")))
        return

    raise SystemExit("неизвестная команда")


if __name__ == "__main__":
    main()
