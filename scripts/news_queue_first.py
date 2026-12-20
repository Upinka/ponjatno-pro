#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Поднять новостные черновики в начало очереди Дзена.

    python scripts/news_queue_first.py

Ставит priority=2 (не 0) ещё не опубликованным строкам рубрики «Новости» — чтобы
новости шли в ближайшие слоты, но не перекрывали другие рубрики (после игр и быта).
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "dzen-manual" / "queue.json"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    q = json.loads(QUEUE.read_text(encoding="utf-8"))
    news = [r for r in q if r.get("rubric") == "novosti" and r.get("status") not in ("deleted", "skip")]
    for r in news:
        r["priority"] = 2  # не 0: новости не должны перекрывать остальные рубрики
    QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("новостным строкам выставлен priority=2:", len(news))


if __name__ == "__main__":
    main()
