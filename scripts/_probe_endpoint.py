#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ищем в JS-бандлах Студии эндпоинт создания публикации."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402

PATTERNS = ["add-publication", "create-publication", "new-publication",
            "publication/create", "createDraft"]

tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
dzen = [t for t in tabs if "dzen.ru/profile/editor" in (t.get("url") or "")]
tab = cdp.Tab(dzen[0]["webSocketDebuggerUrl"]) if dzen else cdp.page_tab()

urls = json.loads(tab.js(
    "JSON.stringify([...document.querySelectorAll('script[src]')]"
    ".map(s=>s.src).filter(u=>u.indexOf('dzen.ru')>=0).slice(0,30))") or "[]")
print("скриптов:", len(urls))
found = {}
for u in urls:
    raw = tab.js("(async()=>{const r=await fetch(%s);const t=await r.text();return t})()"
                 % json.dumps(u))
    if not isinstance(raw, str) or len(raw) < 100:
        continue
    for pat in PATTERNS:
        for m in re.finditer(r"[\"']([^\"']{0,60}%s[^\"']{0,60})[\"']" % re.escape(pat), raw):
            found.setdefault(m.group(1), set()).add(u.rsplit("/", 1)[-1][:40])
    # ищем also editor-api пути целиком
    for m in re.finditer(r"[\"'](/editor-api/v\d/[a-z0-9\-/]{3,60})[\"']", raw):
        found.setdefault(m.group(1), set())
for key in sorted(found):
    if any(p in key for p in PATTERNS) or "publication" in key:
        print(key, "<-", sorted(found[key])[:2])
