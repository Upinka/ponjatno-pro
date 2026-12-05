#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавляет живые черновики Дзена в очередь по их pubid.

    python scripts/queue_from_drafts.py --dry-run 6b148d0434e0bf79e4aedf25 ...
    python scripts/queue_from_drafts.py 6b148d0434e0bf79e4aedf25 ...

Берёт заголовок, объём и обложку из живого черновика, находит статью сайта
через scripts/dzen_match.match, проверяет дубль с опубликованным и только
потом добавляет строку в queue.json + карточку в drafts.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402
import dzen_publish_api as m  # noqa: E402
import dzen_match as dm  # noqa: E402


def main() -> None:
    args = sys.argv[1:]
    dry = "--dry-run" in args
    pids = [a for a in args if not a.startswith("--")]
    if not pids:
        raise SystemExit("нужны pubid")

    t = m.tab()
    articles = dm.load_articles()
    queue = m.load_queue()
    known = {r.get("pubid") for r in queue}
    drafts = json.loads(m.DRAFTS.read_text(encoding="utf-8"))
    cards = {d.get("pubid"): d for d in drafts}
    live = json.loads(m.LIVE_CACHE.read_text(encoding="utf-8")).get("items") or []

    added = 0
    for pid in pids:
        if pid in known:
            print("уже в очереди:", pid)
            continue
        pub, _, _ = m.get_publication(t, pid)
        if not pub:
            print("нет публикации:", pid)
            continue
        content = pub.get("content") or {}
        preview = content.get("preview") or {}
        title = (preview.get("title") or "").strip()
        cover_id = (preview.get("image") or {}).get("id")
        state = (content.get("articleContent") or {}).get("contentState") or "{}"
        try:
            blocks = json.loads(state).get("blocks", [])
        except Exception:
            blocks = []
        text = "\n".join(str(b.get("text") or "") for b in blocks)
        art = dm.match(title, articles)
        dup = m.find_duplicate(title, live)
        print("%s | %5d зн. cover=%s | %s" % (pid[:12], len(text), "да" if cover_id else "НЕТ",
                                              title[:60]))
        if dup:
            print("   ДУБЛЬ с опубликованным: %s — пропуск" % (dup.get("title") or "")[:70])
            continue
        if not art:
            print("   нет пары среди статей сайта — пропуск")
            continue
        if len(text) < m.MIN_TEXT_CHARS or not cover_id:
            print("   мало текста или нет обложки — пропуск")
            continue
        row = {
            "pubid": pid,
            "title": title,
            "chars": len(text),
            "cover_id": cover_id,
            "draft_tags": pub.get("tags") or [],
            "article": art["path"],
            "slug": art["slug"],
            "tags": art.get("tags", ""),
            "cover": art.get("cover", ""),
            "rubric": art.get("rubric", ""),
            "priority": dm.RUBRIC_PRIORITY.get(art.get("rubric"), 9),
        }
        print("   → %s | обложка %s" % (row["slug"], row["cover"]))
        added += 1
        if dry:
            continue
        queue.append(row)
        known.add(pid)
        cards[pid] = {
            "pubid": pid, "title": title, "snippet": (preview.get("snippet") or "")[:300],
            "blocks": len(blocks), "chars": len(text),
            "cover_id": cover_id, "cover_name": row["cover"],
            "tags": [x.strip() for x in (row["tags"] or "").split(",") if x.strip()],
            "status": "draft", "draft_status": "has-unpublished-changes",
            "has_published": False, "text": text, "version": pub.get("version", 0),
        }
        added += 1

    if dry:
        print("dry-run: добавлено было бы:", added)
        return
    m.save_queue(queue)
    m.DRAFTS.write_text(json.dumps(list(cards.values()), ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print("добавлено в очередь:", added, "| всего строк:", len(queue))


if __name__ == "__main__":
    main()
