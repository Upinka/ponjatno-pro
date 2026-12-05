#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Открывает страницу входа и снимает скриншот: что предлагает паспорт."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else "https://passport.yandex.ru/auth/welcome"
SHOT = sys.argv[2] if len(sys.argv) > 2 else "shots/login-01.png"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    if not pages:
        raise SystemExit("нет вкладок")
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    t.bring_to_front()
    t.goto(URL, wait=9)
    print("url:", t.js("location.href"))
    print("title:", t.js("document.title"))
    body = (t.js("document.body.innerText") or "")
    print("--- body ---")
    print(body[:1200])
    shot = t.shot(ROOT / SHOT)
    print("shot:", shot)


if __name__ == "__main__":
    main()
