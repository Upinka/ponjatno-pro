#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Очередь Дзена — хронологически (по времени создания материалов).

    python scripts/news_queue_first.py

Возвращено «как раньше»: готовые материалы выстраиваются по времени создания
(pubid начинается с hex-метки времени) — старые уходят первыми, новые в конец.
Никакого ручного чередования рубрик. Рубрики в течение дня обеспечивает
ротация next_topic (утро — дом и быт/работа, день — дом/работа/игры,
вечер — игры/дом/Новый год).
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "dzen-manual" / "queue.json"
PUBLISHED = ROOT / "dzen-manual" / "published.json"
REWORK = ROOT / "dzen-manual" / "rework.json"


def _ts(r: dict) -> int:
    try:
        return int(str(r.get("pubid"))[:8], 16)
    except Exception:
        return 0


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
        pass
    rework: set = set()
    try:
        rw = json.loads(REWORK.read_text(encoding="utf-8"))
        if isinstance(rw, list):
            rework = {x.get("pubid") for x in rw if isinstance(x, dict)}
    except Exception:
        pass

    ready = [r for r in q if r.get("pubid") and r.get("pubid") not in pub
             and r.get("pubid") not in rework
             and r.get("status") not in ("deleted", "skip", "published")]
    ready.sort(key=_ts)
    # «Утром новости»: свежие новости сегодняшнего дня — первыми (2 штуки),
    # остальные материалы — строго по времени создания.
    from datetime import datetime as _dt
    _today = _dt.now().date()
    def _is_fresh_news(r):
        if r.get("rubric") != "novosti":
            return False
        try:
            return _dt.fromtimestamp(_ts(r)).date() == _today
        except Exception:
            return False
    news_today = [r for r in ready if _is_fresh_news(r)]
    rest_ready = [r for r in ready if not _is_fresh_news(r)]
    ready = news_today + rest_ready
    for i, r in enumerate(ready):
        r["priority"] = i
    rest = [r for r in q if r not in ready]
    QUEUE.write_text(json.dumps(ready + rest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("очередь по времени (pubid):", len(ready))
    for r in ready[:5]:
        print("  ", r["priority"], r.get("rubric"), (r.get("title") or "")[:50])


if __name__ == "__main__":
    main()
