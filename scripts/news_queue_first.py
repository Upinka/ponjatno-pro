#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Поднять новостные черновики в начало очереди Дзена.

    python scripts/news_queue_first.py

Ставит priority=0 (и переносит в начало queue.json) всем ещё не опубликованным
строкам рубрики «Новости» — чтобы свежие новости ушли в ближайшие слоты.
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
    other = [r for r in q if r not in news]
    for r in news:
        r["priority"] = 0
    QUEUE.write_text(json.dumps(news + other, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("новостных строк в начале очереди:", len(news))


if __name__ == "__main__":
    main()
