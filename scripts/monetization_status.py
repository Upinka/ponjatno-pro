#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мониторинг условия монетизации Дзена: 30 часов просмотра от подписчиков за 30 дней.

    python scripts/monetization_status.py        — снять текущее значение и записать в историю
    python scripts/monetization_status.py --show — только показать последнюю запись
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "analytics" / "monetization_history.jsonl"
STATS_URL = "https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/publications-stat"
MON_URL = "https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/money"


def parse(text: str) -> dict:
    """Вытащить остаток до 30 часов и текущие часы из текста страницы монетизации."""
    info = {"raw": ""}
    m = re.search(r"Ещё\s*([^\n]{1,40}?)\n", text)
    if m:
        info["remaining"] = m.group(1).strip()
    m = re.search(r"([\d\s]+ч\s*\d+\s*мин|\d+\s*мин)\s*\n\s*\n?\s*0\s*\n\s*30\s*ч", text)
    if m:
        info["have"] = m.group(1).strip()
    m = re.search(r"Наберите\s+30\s*часов[^\n]*", text)
    if m:
        info["rule"] = m.group(0).strip()
    m = re.search(r"подписчиков[^\n]{0,80}", text)
    return info


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--show" in sys.argv:
        if HIST.exists():
            print(HIST.read_text(encoding="utf-8").strip().splitlines()[-1])
        else:
            print("история пуста")
        return

    sys.path.insert(0, str(ROOT / "scripts"))
    import cdp  # noqa: E402

    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        print("нет открытой вкладки Дзена — пропускаю")
        return
    tab = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    tab.goto(MON_URL, wait=9)
    text = ""
    for _ in range(5):
        text = str(tab.js("(document.body.innerText||'').slice(0,4000)"))
        if "Наберите" in text or "Ещё" in text:
            break
        time.sleep(2)
    info = parse(text)
    info["at"] = datetime.now().isoformat(timespec="seconds")
    HIST.parent.mkdir(parents=True, exist_ok=True)
    with HIST.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(info, ensure_ascii=False) + "\n")
    print("монетизация:", info.get("remaining") or "не распознано", "| сейчас:", info.get("have") or "?")


if __name__ == "__main__":
    main()
