#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Прикрепление обложки к черновику Дзена через UI + перехват запроса загрузки."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CH = "6b03b148397a0d2ee6fd26d9"


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        return 0 if "dzen.ru/profile/editor" in u else 9

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    url = sys.argv[1]
    image = Path(sys.argv[2]).resolve()
    t = tab()
    t.call("Page.enable")
    t.call("DOM.enable")
    t.call("Page.navigate", url=url)
    time.sleep(7)
    print("url:", t.js("location.href"))

    # ищем кликабельные элементы обложки
    info = t.js("""(() => {
      const out = [];
      for (const el of document.querySelectorAll('button,[role=button],div[class*=cover],div[class*=Cover],div[class*=preview],div[class*=Preview]')) {
        const txt = (el.textContent||'').trim();
        const r = el.getBoundingClientRect();
        if (r.width > 40 && r.height > 20 && r.width < 900 && txt.length < 60) {
          out.push({tag: el.tagName, cls: String(el.className).slice(0,100), txt: txt.slice(0,50),
                    x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)});
        }
      }
      return JSON.stringify(out.slice(0, 40));
    })()""")
    print("кандидаты:", str(info)[:2500])

    files = t.js("JSON.stringify([...document.querySelectorAll('input[type=file]')].map(i=>({accept:i.accept,cls:String(i.className).slice(0,80)})))")
    print("file inputs:", files)
    t.shot(ROOT / "shots" / "cover-before.png")


if __name__ == "__main__":
    main()
