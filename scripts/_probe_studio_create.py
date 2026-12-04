#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Осмотр страницы Студии: где кнопка «Создать» и как выглядит меню."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402

URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"

tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
dzen = [t for t in tabs if "dzen.ru/profile/editor" in (t.get("url") or "")]
tab = cdp.Tab(dzen[0]["webSocketDebuggerUrl"]) if dzen else cdp.page_tab()
print("вкладка:", tab.js("location.href"))
if not dzen:
    tab.goto(URL, wait=6)
    time.sleep(1)

print("csrf:", bool(tab.js("String(window._csrfToken||'').slice(0,10)")))
raw = tab.js("""JSON.stringify({
  buttons: [...document.querySelectorAll('button,[role=button],a')]
    .map(e => ((e.textContent||'').trim()).slice(0,40))
    .filter(x => x && x.length < 40).slice(0, 40),
  create: [...document.querySelectorAll('button,[role=button],a')]
    .filter(e => /Создать|создать|Новая|Новый/.test(e.textContent||''))
    .map(e => ({tag: e.tagName, text: (e.textContent||'').trim().slice(0,40),
                href: e.getAttribute('href') || '',
                dt: e.getAttribute('data-testid') || ''}))
})""")
print(raw)
