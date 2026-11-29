#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация через UI редактора (JS-клики по реальному приложению).

    python scripts/dzen_ui_publish.py <pubid>

Кликает «Опубликовать» в шапке и подтверждает в панели предпросмотра.
Если появляется капча — фиксирует и выходит с кодом 2.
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


def state(t: cdp.Tab) -> dict:
    raw = t.js("""(() => {
      const dlg = [...document.querySelectorAll('[role=dialog],[class*=modal],[class*=Modal]')]
        .filter(e => e.getBoundingClientRect().width > 250);
      return JSON.stringify({
        url: location.href,
        dialogs: dlg.map(d => (d.innerText||'').slice(0,300)),
        buttons: [...document.querySelectorAll('button')].map(b=>(b.textContent||'').trim()).filter(Boolean).slice(0,20),
        body: (document.body.innerText||'').slice(0,400)
      });
    })()""")
    return json.loads(raw or "{}")


def js_click(t: cdp.Tab, sel: str) -> str:
    return str(t.js("(() => { const b = %s; if (!b) return 'НЕТ'; b.click(); return 'ok'; })()" % sel))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pubid = sys.argv[1]
    t = tab()
    t.call("Page.enable")
    t.call("Fetch.enable", patterns=[{"urlPattern": "*update-publication-content-and-publish*",
                                      "requestStage": "Response"}])
    t.goto("https://dzen.ru/profile/editor/id/%s/%s/edit" % (CH, pubid), wait=7)
    print("url:", t.js("location.href"))

    print("клик «Опубликовать»:", js_click(t, "([...document.querySelectorAll('button')].find(b=>(b.textContent||'').trim()==='Опубликовать'))"))
    time.sleep(3)
    s = state(t)
    print("панель:", s.get("buttons"))

    print("подтверждение:", js_click(t, """([...document.querySelectorAll('button')]
        .filter(b => (b.textContent||'').trim() === 'Опубликовать' && b.closest('[class*=modal]'))
        .pop())"""))

    # ждём ответа приложения (до 30 с)
    t.ws.settimeout(1.0)
    deadline = time.time() + 30
    publish_response = None
    while time.time() < deadline:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        m = data.get("method", "")
        if m == "Fetch.requestPaused":
            p = data["params"]
            req = p.get("request", {})
            rid = p["requestId"]
            print("ответ перехвачен:", req.get("url", "")[:120])
            try:
                body = t.call("Fetch.getResponseBody", requestId=rid)
                txt = body.get("result", {}).get("body", "")
                publish_response = txt
                print("тело ответа:", txt[:1500])
            except Exception as e:
                print("не прочитать тело:", e)
            t.call("Fetch.continueRequest", requestId=rid)
            break

    t.call("Fetch.disable")
    time.sleep(4)
    s2 = state(t)
    print("\nпосле:", s2.get("url"))
    print("диалоги:", json.dumps(s2.get("dialogs"), ensure_ascii=False)[:600])
    print("кнопки:", s2.get("buttons"))
    print("текст:", s2.get("body", "").replace("\n", " | ")[:350])
    t.shot(ROOT / "shots" / ("ui-publish-%s.png" % pubid))

    captcha = (publish_response or "").lower().count("captcha") > 0
    ok = "/edit" not in (s2.get("url") or "")
    print("\nитог: captcha=%s, страница ушла из редактора=%s" % (captcha, ok))
    if captcha:
        print("!!! КАПЧА — останавливаюсь")
        sys.exit(2)


if __name__ == "__main__":
    main()
