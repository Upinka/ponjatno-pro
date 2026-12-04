#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_item по всем строкам очереди: что реально мешает публикации."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402


def main() -> None:
    rows = json.loads(m.QUEUE.read_text(encoding="utf-8"))
    drafts = m.load_drafts()
    published = m.load_published()
    deleted = m.published_deleted()
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    live = m.fetch_live_published(t)
    print("live published:", len(live))
    for row in rows:
        problems = m.check_item(row, live, drafts, published, deleted)
        print("%s | %-55s | chars=%s | %s" % (
            row.get("pubid"), (row.get("title") or "")[:55], row.get("chars"),
            "; ".join(problems) if problems else "READY"))


if __name__ == "__main__":
    main()
