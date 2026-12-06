#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Восстанавливает обложку черновика, если редактор её потерял при сохранении."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402
from dzen_create_from_site import set_cover_from_body, upload_cover  # noqa: E402

PID = sys.argv[1]
row = m.find_row(PID) or {}
cover = (row.get("cover") or "").strip()
path = m.COVERS / cover
print("material:", row.get("title"), "| cover:", cover, "| exists:", path.exists())
if not path.exists():
    raise SystemExit("нет файла обложки")
t = m.tab()
pub, _, kind = m.get_publication(t, PID)
prev = ((pub.get("content") or {}).get("preview") or {})
print("before: status", m.pub_status(pub), "| image",
      (prev.get("image") or {}).get("id"), "| kind", kind)
img = upload_cover(t, PID, path)
print("upload:", (img or {}).get("id"))
ok = set_cover_from_body(t, PID, img or {})
print("cover restored:", ok)
pub2, _, _ = m.get_publication(t, PID)
prev2 = ((pub2.get("content") or {}).get("preview") or {})
print("after: image", (prev2.get("image") or {}).get("id"),
      "| cdn:", json.dumps(m.cover_cdn_ok(t, prev2.get("image") or {}), ensure_ascii=False)[:200])
