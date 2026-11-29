#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка обложек: прикрепить недостающие и снять доказательство из превью.

    python scripts/verify_covers.py <pubid> [<pubid> ...]

Для каждого материала:
  1) обложка берётся ТОЛЬКО из static/covers (add-image-from-url);
  2) открывается панель «Публикация» и проверяется карточка превью;
  3) делается скриншот shots/preview-cover-<pubid>.png;
  4) результат пишется в dzen-manual/covers_check.json.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa: E402

MAN = ROOT / "dzen-manual"


def main() -> None:
    ids = sys.argv[1:]
    if not ids:
        raise SystemExit("нужны pubid")
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    out = {}
    for pubid in ids:
        row = m.find_row(pubid) or {}
        print("\n=== %s | %s" % (pubid, (row.get("title") or "")[:60]))
        print("    файл обложки:", row.get("cover"), "| на диске:", bool(m.cover_path(row)))
        res = m.ensure_cover_verified(t, row, pubid)
        print("    ok:", res["ok"], "| файл:", res.get("cover_file"),
              "| картинка:", (res.get("cover") or {}).get("imageName"))
        print("    превью:", json.dumps({k: v for k, v in (res.get("evidence") or {}).items()
                                        if k in ("ok", "reason", "shot")}, ensure_ascii=False))
        if res.get("problems"):
            print("    проблемы:", res["problems"])
        out[pubid] = {"ok": res["ok"], "cover_file": res.get("cover_file"),
                      "cover_id": (res.get("cover") or {}).get("id"),
                      "cover_image": (res.get("cover") or {}).get("imageName"),
                      "shot": (res.get("evidence") or {}).get("shot"),
                      "problems": res.get("problems") or [],
                      "title": row.get("title")}

    path = MAN / "covers_check.json"
    old = {}
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    old.update(out)
    m.atomic_write_json(path, old)
    print("\nзаписано:", path)
    ok = sum(1 for v in out.values() if v["ok"])
    print("подтверждено обложек: %d из %d" % (ok, len(out)))


if __name__ == "__main__":
    main()
