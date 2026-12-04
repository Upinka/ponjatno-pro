#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Показываем content.preview целиком и inlineStyleRanges с жирным."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402

t = m.tab()
t.bring_to_front()
m.ensure_origin(t)
pub, res, kind = m.get_publication(t, sys.argv[1])
content = pub.get("content") or {}
print("--- preview ---")
print(json.dumps(content.get("preview") or {}, ensure_ascii=False, indent=1)[:1500])
state = json.loads((content.get("articleContent") or {}).get("contentState") or "{}")
print("\n--- блок с inlineStyleRanges (жирный) ---")
for b in state.get("blocks") or []:
    if b.get("inlineStyleRanges"):
        print(json.dumps(b, ensure_ascii=False, indent=1)[:900])
        break
print("\n--- blockquote ---")
for b in state.get("blocks") or []:
    if b.get("type") == "blockquote":
        print(json.dumps(b, ensure_ascii=False, indent=1)[:700])
        break
print("\n--- последние 2 блока ---")
print(json.dumps((state.get("blocks") or [])[-2:], ensure_ascii=False, indent=1)[:900])
