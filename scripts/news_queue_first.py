#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Балансировка очереди Дзена: готовые материалы чередуются по рубрикам.

    python scripts/news_queue_first.py

Раньше скрипт поднимал все новости в начало очереди (priority=0) — из-за этого
новости перекрывали другие рубрики. Теперь готовые материалы выстраиваются
по кругу: игры → дом и быт → ИИ → работа → Новый год → новости → снова игры…
Так ни одна рубрика не занимает очередь целиком, а свежие новости попадают
в первые слоты вместе с остальными.
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "dzen-manual" / "queue.json"
PUBLISHED = ROOT / "dzen-manual" / "published.json"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    q = json.loads(QUEUE.read_text(encoding="utf-8"))
    pub: set = set()
    try:
        pj = json.loads(PUBLISHED.read_text(encoding="utf-8"))
        if isinstance(pj, list):
            pub = {x.get("pubid") for x in pj if isinstance(x, dict)}
        elif isinstance(pj, dict):
            pub = set(pj.keys())
    except Exception:
        pub = set()

    ready = [r for r in q if r.get("pubid") and r.get("pubid") not in pub
             and r.get("status") not in ("deleted", "skip", "published")]
    others = [r for r in q if r not in ready]

    groups: dict[str, list] = {}
    for r in ready:
        groups.setdefault(r.get("rubric") or "?", []).append(r)

    order = ["igry", "dom-i-byt", "ii-instrumenty", "rabota-i-dohod",
             "novyj-god", "novosti", "karta-i-put", "muzyka"]
    order += [k for k in groups if k not in order]

    interleaved: list = []
    while True:
        added = False
        for rub in order:
            g = groups.get(rub) or []
            if g:
                interleaved.append(g.pop(0))
                added = True
        if not added:
            break

    for i, r in enumerate(interleaved):
        r["priority"] = i

    QUEUE.write_text(json.dumps(interleaved + others, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    print("готовые материалы переставлены по кругу рубрик:", len(interleaved))
    print("первые 6:", [f'{r.get("rubric")} (p{i})' for i, r in enumerate(interleaved[:6])])


if __name__ == "__main__":
    main()
