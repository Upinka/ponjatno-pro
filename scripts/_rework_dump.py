#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Диагностика rework: полный текст черновика + предложения с риск-цифрами."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402

OUT = ROOT / "dzen-manual" / "rework-text"
OUT.mkdir(parents=True, exist_ok=True)

SENT = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")


def main() -> None:
    only = sys.argv[1:]
    rows = json.loads((ROOT / "dzen-manual" / "rework.json").read_text(encoding="utf-8"))
    q = {r["pubid"]: r for r in json.loads(m.QUEUE.read_text(encoding="utf-8"))}
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    for r in rows:
        pubid = r["pubid"]
        if only and pubid not in only:
            continue
        pub, _, kind = m.get_publication(t, pubid)
        if not pub:
            print("=== %s | НЕТ ДОСТУПА: %s" % (pubid, kind))
            continue
        ac = (pub.get("content") or {}).get("articleContent") or {}
        raw = ac.get("contentState")
        state = json.loads(raw) if isinstance(raw, str) else {"blocks": []}
        blocks = state.get("blocks") or []
        text = "\n".join(str(b.get("text") or "") for b in blocks)
        (OUT / (pubid + ".txt")).write_text(text, encoding="utf-8")
        row = q.get(pubid) or {}
        cover = ((pub.get("content") or {}).get("preview") or {}).get("image") or {}
        print("\n=== %s | %s" % (pubid, r.get("title")))
        print("chars=%d blocks=%d cover=%s article=%s cover_file=%s"
              % (len(text), len(blocks), bool(cover.get("id")),
                 row.get("article"), row.get("cover")))
        print("risky=%s" % m.risky_numbers(text))
        print("sources=%s" % m.source_mentions(text)[:5])
        print("foreign=%s" % [x for x in m.FOREIGN_MARKERS if x in text.lower()])
        for i, b in enumerate(blocks):
            bt = str(b.get("text") or "")
            if m.NUMBER_RISK.search(bt):
                for s in SENT.findall(bt):
                    if m.NUMBER_RISK.search(s):
                        print("  [b%d] %s" % (i, s.strip()[:400]))
    print("\nтексты сохранены в", OUT)


if __name__ == "__main__":
    main()
