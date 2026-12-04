#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Осмотр главной страницы Студии: кнопки, ссылки, data-testid."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402

URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru"
tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
dzen = [t for t in tabs if "dzen.ru/profile/editor" in (t.get("url") or "")]
tab = cdp.Tab(dzen[0]["webSocketDebuggerUrl"]) if dzen else cdp.page_tab()
tab.bring_to_front()
tab.goto(URL, wait=7)
time.sleep(2)
print("url:", tab.js("location.href"))
print("\n--- кнопки ---")
print(tab.js("""JSON.stringify([...document.querySelectorAll('button,[role=button]')]
  .map(e=>({t:(e.textContent||'').trim().slice(0,30),
            dt:e.getAttribute('data-testid')||'',
            aria:e.getAttribute('aria-label')||'',
            vis:e.getBoundingClientRect().width>0}))
  .filter(x=>x.vis).slice(0,30))"""))
print("\n--- ссылки с edit/new ---")
print(tab.js("""JSON.stringify([...document.querySelectorAll('a')]
  .map(a=>a.getAttribute('href')||'')
  .filter(h=>/edit|new|create/i.test(h)).slice(0,20))"""))
