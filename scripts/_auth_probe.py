#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка авторизации в Дзене: куки, редактор, признак «Войти»."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tabs = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not tabs:
        raise SystemExit("нет вкладки Дзена")
    t = cdp.Tab(tabs[0]["webSocketDebuggerUrl"])
    res = t.call("Network.getCookies", urls=["https://dzen.ru", "https://dzen.ru/profile/editor"])
    cookies = (res.get("result") or {}).get("cookies") or []
    print("cookies:", len(cookies))
    for c in cookies:
        print("  %-28s len=%-5d expires=%s" % (c.get("name"), len(c.get("value") or ""),
                                               c.get("expires")))
    t.goto("https://dzen.ru/profile/editor/ponjatno-pro.ru/publications", wait=8)
    print("url:", t.js("location.href"))
    body = (t.js("document.body.innerText") or "")[:400]
    print("--- body ---")
    print(body.replace("\n", " | ")[:400])
    print("has_login_button:", t.js(
        "[...document.querySelectorAll('button,a')].some(e => /Войти|Вход/.test((e.innerText||'').trim()))"))
    print("csrf:", t.js("!!window._csrfToken"))


if __name__ == "__main__":
    main()
