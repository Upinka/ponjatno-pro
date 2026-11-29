#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точечная правка текста черновика Дзена: замена строк в блоках contentState.

    python scripts/dzen_fix_text.py <pubid> --replace "старое=>новое" ["...=>..."]

Печатает, сколько блоков совпало по каждой замене (молчаливых «ничего не
сделал» не бывает), делает резервную копию и проверяет результат теми же
правилами, что и публикатор (risky_numbers / FOREIGN_MARKERS).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa: E402

BACKUPS = ROOT / "dzen-manual" / "content-backups"


def blocks_text(state: dict) -> str:
    return "\n".join(str(b.get("text") or "") for b in state.get("blocks") or [])


def main() -> None:
    pubid = sys.argv[1]
    pairs = []
    for i, a in enumerate(sys.argv):
        if a == "--replace" and i + 1 < len(sys.argv):
            old, _, new = sys.argv[i + 1].partition("=>")
            pairs.append((old, new))
    if not pairs:
        raise SystemExit('нужно --replace "старое=>новое"')

    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        raise SystemExit("нет публикации: " + kind)

    ac = (pub.get("content") or {}).get("articleContent") or {}
    raw = ac.get("contentState")
    state = json.loads(raw) if isinstance(raw, str) else {"blocks": [], "entityMap": {}}
    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup = BACKUPS / ("%s.before-fix.json" % pubid)
    backup.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    print("резервная копия:", backup)

    before = blocks_text(state)
    print("до: risky=%s foreign=%s" % (m.risky_numbers(before),
                                       [x for x in m.FOREIGN_MARKERS if x in before.lower()]))
    total = 0
    for old, new in pairs:
        hits = 0
        for b in state.get("blocks") or []:
            txt = b.get("text") or ""
            if old and old in txt:
                b["text"] = txt.replace(old, new)
                hits += 1
        total += hits
        print("  [%d блок(ов)] %s => %s" % (hits, old[:60], new[:60]))

    if not total:
        raise SystemExit("ни одна замена не совпала — правка НЕ применена")

    res = m.update_content(t, pubid, pub, content_state=state)
    print("сохранение:", res.get("status"), str(res.get("body"))[:160])

    pub2, _, _ = m.get_publication(t, pubid)
    cs2 = (((pub2 or {}).get("content") or {}).get("articleContent") or {}).get("contentState")
    state2 = json.loads(cs2) if isinstance(cs2, str) else {}
    after = blocks_text(state2)
    print("после: risky=%s foreign=%s" % (m.risky_numbers(after),
                                          [x for x in m.FOREIGN_MARKERS if x in after.lower()]))
    problems = m.check_item(m.find_row(pubid) or {"pubid": pubid}, m.fetch_live_published(t),
                            {})
    print("проверки публикатора:", problems or "чисто")


if __name__ == "__main__":
    main()
