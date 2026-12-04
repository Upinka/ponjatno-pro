#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Смотрим структуру articleContent существующего черновика (для создания новых)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402

pubid = sys.argv[1]
t = m.tab()
t.bring_to_front()
m.ensure_origin(t)
pub, res, kind = m.get_publication(t, pubid)
if not pub:
    print("нет публикации:", kind, str(res.get("body"))[:300])
    raise SystemExit(1)
content = pub.get("content") or {}
art = content.get("articleContent") or {}
print("articleContent keys:", list(art.keys()))
state = json.loads(art.get("contentState") or "{}")
print("contentState keys:", list(state.keys()))
blocks = state.get("blocks") or []
print("blocks:", len(blocks))
types = {}
for b in blocks:
    types[b.get("type")] = types.get(b.get("type"), 0) + 1
print("block types:", types)
print("\n--- первые 3 блока ---")
print(json.dumps(blocks[:3], ensure_ascii=False, indent=1)[:2500])
print("\n--- блок с сущностями (ссылка) ---")
for b in blocks:
    if b.get("entityRanges"):
        print(json.dumps(b, ensure_ascii=False, indent=1)[:1200])
        break
print("\n--- entityMap ---")
print(json.dumps(state.get("entityMap") or {}, ensure_ascii=False, indent=1)[:1500])
print("\n--- прочие поля статьи ---")
print(json.dumps({k: str(v)[:200] for k, v in content.items() if k != "articleContent"},
                 ensure_ascii=False, indent=1)[:1500])
print("\n--- privateData ---")
print(json.dumps(pub.get("privateData") or {}, ensure_ascii=False, indent=1)[:1200])
print("\n--- top-level keys ---")
print(sorted(pub.keys()))
