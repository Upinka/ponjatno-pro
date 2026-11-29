#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ждём, пока владелец пройдёт капчу, и продолжаем публикацию.

    python scripts/dzen_wait_captcha.py [pubid] [минуты]

Каждые 10 секунд проверяет, есть ли в редакторе диалог капчи.
Как только он исчез — повторяет публикацию через UI и проверяет результат.
"""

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
        return 0 if "dzen.ru/profile/editor" in u else (9 if u.startswith("about:") else 5)

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


CAPTCHA_JS = """(() => {
  const txt = (document.body.innerText || '');
  const hasPhrase = txt.indexOf('не робот') >= 0 || txt.indexOf('Подтвердите') >= 0;
  const ifr = [...document.querySelectorAll('iframe')].map(f => f.src || '');
  const vk = ifr.filter(s => s.indexOf('vk') >= 0 || s.indexOf('captcha') >= 0);
  return JSON.stringify({phrase: hasPhrase, vk_iframes: vk, url: location.href});
})()"""


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pubid = sys.argv[1] if len(sys.argv) > 1 else "6b095eed2680b012bd2d1022"
    minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0

    t = tab()
    deadline = time.time() + minutes * 60
    last = None
    while time.time() < deadline:
        try:
            st = json.loads(t.js(CAPTCHA_JS) or "{}")
        except Exception as exc:
            print("ошибка опроса:", exc)
            time.sleep(10)
            continue
        if st.get("phrase") != last:
            print("[%s] капча на экране: %s | %s" % (
                time.strftime("%H:%M:%S"), st.get("phrase"), st.get("url")))
            last = st.get("phrase")
        if not st.get("phrase"):
            print("капча ушла — пробую опубликовать")
            break
        time.sleep(10)
    else:
        print("капча не пройдена за %.0f мин" % minutes)
        sys.exit(3)

    # повтор публикации через UI
    js_click = lambda sel: t.js("(() => { const b = %s; if (!b) return 'НЕТ'; b.click(); return 'ok'; })()" % sel)
    print("клик Опубликовать:", js_click("([...document.querySelectorAll('button')].find(b=>(b.textContent||'').trim()==='Опубликовать'))"))
    time.sleep(3)
    print("подтверждение:", js_click("""([...document.querySelectorAll('button')]
        .filter(b => (b.textContent||'').trim() === 'Опубликовать' && b.closest('[class*=modal]'))
        .pop())"""))
    time.sleep(6)
    print("url:", t.js("location.href"))
    print("капча снова:", json.loads(t.js(CAPTCHA_JS) or "{}").get("phrase"))
    t.shot(ROOT / "shots" / ("after-captcha-%s.png" % pubid))


if __name__ == "__main__":
    main()
