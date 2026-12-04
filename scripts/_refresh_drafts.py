#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Обновляет drafts.json живым текстом черновиков из очереди (без навигации)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402


def main() -> None:
    rows = json.loads(m.QUEUE.read_text(encoding="utf-8"))
    drafts = json.loads(m.DRAFTS.read_text(encoding="utf-8"))
    by_id = {d["pubid"]: d for d in drafts}
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    for row in rows:
        pubid = row["pubid"]
        pub, _, kind = m.get_publication(t, pubid)
        if not pub:
            print("SKIP", pubid, kind)
            continue
        art = (pub.get("content") or {}).get("articleContent") or {}
        try:
            blocks = json.loads(art.get("contentState") or "{}").get("blocks", [])
        except Exception:
            blocks = []
        text = "\n".join(str(b.get("text") or "") for b in blocks)
        img = ((pub.get("content") or {}).get("preview") or {}).get("image") or {}
        card = by_id.get(pubid) or {"pubid": pubid}
        card.update({
            "pubid": pubid,
            "title": (((pub.get("content") or {}).get("preview") or {}).get("title") or "").strip(),
            "chars": len(text),
            "blocks": len(blocks),
            "cover_id": img.get("id"),
            "text": text,
        })
        by_id[pubid] = card
        row["chars"] = len(text)
        print("%s chars=%d cover=%s" % (pubid, len(text), bool(img.get("id"))))
    m.DRAFTS.write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=1),
                        encoding="utf-8")
    m.QUEUE.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("обновлено черновиков:", len(by_id), "| очередь:", len(rows))


if __name__ == "__main__":
    main()
