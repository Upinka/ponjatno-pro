#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пересобирает rework.json по живым проверкам check_item (единый источник правды)."""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402

MSK = timezone(timedelta(hours=3))


def main() -> None:
    rows = json.loads(m.QUEUE.read_text(encoding="utf-8"))
    drafts = m.load_drafts()
    published = m.load_published()
    deleted = m.published_deleted()
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    live = m.fetch_live_published(t)
    out = []
    for row in rows:
        if m.row_status(row) in m.DONE_STATUSES | m.DEAD_STATUSES:
            continue
        problems = m.check_item(row, live, drafts, published, deleted)
        if not problems:
            continue
        out.append({
            "pubid": row["pubid"], "title": row.get("title"),
            "slug": row.get("slug"), "article": row.get("article"),
            "cover_file": row.get("cover"), "problems": problems,
            "checked_at": datetime.now(MSK).isoformat(timespec="seconds"),
            "source": "live-check", "status": "rework",
        })
    m.REWORK.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("в rework:", len(out))
    for r in out:
        print("-", r["pubid"], "|", (r["title"] or "")[:55], "|", "; ".join(r["problems"])[:110])


if __name__ == "__main__":
    main()
