#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скриншот-доказательство: диалог «Добавление публикации в подборку» со всеми подборками.

    python scripts/_evidence_dialog.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

STUDIO = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"

OPEN_MENU = """(async () => {
  const bs = [...document.querySelectorAll('button')]
    .filter(b => (b.getAttribute('aria-label') || '') === 'Меню публикации');
  if (!bs[0]) return 'нет кнопки меню';
  bs[0].click();
  await new Promise(r => setTimeout(r, 900));
  return 'меню открыто';
})()"""

CLICK_SUITE = """(async () => {
  const el = [...document.querySelectorAll('li,button,a,[role=menuitem]')]
    .find(e => (e.textContent || '').trim() === 'Добавить в подборку');
  if (!el) return 'нет пункта';
  el.click();
  await new Promise(r => setTimeout(r, 1500));
  return 'диалог открыт';
})()"""

SCROLL_LIST = """(() => {
  const boxes = [...document.querySelectorAll('div')]
    .filter(d => d.scrollHeight > d.clientHeight + 40
                 && /Один вечер|Нейросеть|Добавление|подборк/i.test(d.innerText || ''));
  if (!boxes.length) return 'нет скролла';
  const box = boxes[0];
  box.scrollTop = box.scrollHeight;
  return 'прокручено: ' + box.scrollTop + '/' + box.scrollHeight;
})()"""


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    hits = [p for p in pages if "ponjatno-pro.ru/publications" in (p.get("url") or "")]
    if not hits:
        raise SystemExit("нет вкладки студии с публикациями")
    t = cdp.Tab(hits[0]["webSocketDebuggerUrl"], timeout=180)
    t.goto(STUDIO, wait=6)
    print(t.js("!!window._csrfToken"))
    print(t.js(OPEN_MENU))
    print(t.js(CLICK_SUITE))
    time.sleep(1.0)
    shot1 = t.shot(ROOT / "shots" / "collections-studio-dialog.png")
    print("снимок 1:", shot1)
    print(t.js(SCROLL_LIST))
    time.sleep(0.8)
    shot2 = t.shot(ROOT / "shots" / "collections-studio-dialog-2.png")
    print("снимок 2:", shot2)
    txt = t.js("(document.querySelector('[role=dialog]')||document.body).innerText")
    (ROOT / "shots" / "_dialog_final.txt").write_text(txt or "", encoding="utf-8")
    print("текст диалога ->", len(txt or ""))


if __name__ == "__main__":
    main()
