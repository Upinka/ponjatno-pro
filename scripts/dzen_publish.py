#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация черновиков Дзена: отладка и массовый прогон.

    python scripts/dzen_publish.py probe <n>       — разбор экрана публикации
    python scripts/dzen_publish.py one <n>         — опубликовать черновик №n
    python scripts/dzen_publish.py batch [N]       — опубликовать N подряд (по умолчанию 5)
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

DRAFTS_URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"
CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"


def tab() -> cdp.Tab:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    chosen = (dzen or tabs)[0]
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


def rect_of(tab: cdp.Tab, js_find: str) -> dict | None:
    raw = tab.js("(() => { const el = %s; if (!el) return ''; "
                 "const r = el.getBoundingClientRect(); "
                 "return JSON.stringify({x:r.x+r.width/2, y:r.y+r.height/2, w:r.width, h:r.height}); })()"
                 % js_find)
    return json.loads(raw) if raw else None


def real_click(tab: cdp.Tab, x: float, y: float) -> None:
    tab.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    time.sleep(0.3)
    tab.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    time.sleep(0.15)
    tab.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)


def draft_urls(tab: cdp.Tab) -> list[str]:
    tab.goto(DRAFTS_URL, wait=5)
    raw = tab.js("JSON.stringify([...document.querySelectorAll('a')]"
                 ".map(a=>a.getAttribute('href')||'').filter(h=>/\\/edit$/.test(h)))")
    return ["https://dzen.ru" + h for h in json.loads(raw or "[]")]


def screen_state(tab: cdp.Tab) -> dict:
    raw = tab.js("""(() => {
      const dialogs = [...document.querySelectorAll('[role=dialog], [class*=modal], [class*=Modal]')]
        .filter(e => e.getBoundingClientRect().width > 200);
      const buttons = [...document.querySelectorAll('button')]
        .map(b => (b.textContent||'').trim()).filter(Boolean);
      return JSON.stringify({
        dialogs: dialogs.length,
        dialogText: dialogs.length ? dialogs[0].innerText.slice(0, 400) : '',
        buttons: buttons.slice(0, 25),
        url: location.href
      });
    })()""")
    return json.loads(raw or "{}")


def probe(index: int) -> None:
    t = tab()
    urls = draft_urls(t)
    if index > len(urls):
        raise SystemExit("нет такого черновика")
    url = urls[index - 1]
    print("черновик:", url)
    t.goto(url, wait=6)
    before = screen_state(t)
    print("до клика:", json.dumps({k: before.get(k) for k in ("dialogs", "buttons")}, ensure_ascii=False)[:300])

    btn = rect_of(t, "[...document.querySelectorAll('button')].find(b=>(b.textContent||'').trim()==='Опубликовать')")
    print("кнопка:", btn)
    if not btn:
        return
    real_click(t, btn["x"], btn["y"])
    time.sleep(4)
    after = screen_state(t)
    print("после клика: dialogs =", after.get("dialogs"))
    print("кнопки:", json.dumps(after.get("buttons"), ensure_ascii=False)[:400])
    print("текст диалога:", (after.get("dialogText") or "")[:400].replace("\n", " | "))
    print("url:", after.get("url"))
    t.shot(ROOT / "shots" / ("probe-%d.png" % index))


def publish_one(t: cdp.Tab, url: str) -> bool:
    t.goto(url, wait=6)
    btn = rect_of(t, "[...document.querySelectorAll('button')].find(b=>(b.textContent||'').trim()==='Опубликовать')")
    if not btn:
        print("  нет кнопки Опубликовать")
        return False
    real_click(t, btn["x"], btn["y"])
    time.sleep(4)

    state = screen_state(t)
    if state.get("dialogs"):
        # подтверждаем в модалке
        confirm = rect_of(t, """[...document.querySelectorAll('[role=dialog] button, [class*=modal] button')]
            .filter(b=>(b.textContent||'').trim()==='Опубликовать').pop()""")
        if confirm:
            real_click(t, confirm["x"], confirm["y"])
            time.sleep(6)
    final = screen_state(t)
    ok = "публикац" in (final.get("url") or "") or "/edit" not in (final.get("url") or "")
    print("  итог:", final.get("url"), "| модалок:", final.get("dialogs"))
    return ok


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    command = args[0] if args else "probe"

    if command == "probe":
        probe(int(args[1]) if len(args) > 1 else 1)
        return

    t = tab()
    urls = draft_urls(t)
    print("черновиков:", len(urls))
    if command == "one":
        ok = publish_one(t, urls[int(args[1]) - 1])
        print("опубликован:", ok)
        return

    if command == "batch":
        count = int(args[1]) if len(args) > 1 else 5
        done = 0
        for i, url in enumerate(urls[:count], start=1):
            print("[%d/%d] %s" % (i, count, url))
            if publish_one(t, url):
                done += 1
        print("опубликовано:", done, "из", count)
        return

    raise SystemExit("неизвестная команда")


if __name__ == "__main__":
    main()
