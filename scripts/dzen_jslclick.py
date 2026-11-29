#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка, почему не открывается панель публикации: JS-клик + логи консоли."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        return 0 if "dzen.ru/profile/editor" in u else 9

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def drain(t: cdp.Tab, seconds: float) -> list[str]:
    out = []
    t.ws.settimeout(0.6)
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            d = json.loads(t.ws.recv())
        except Exception:
            continue
        m = d.get("method", "")
        p = d.get("params", {})
        if m == "Runtime.consoleAPICalled":
            args = " ".join(str(a.get("value", a.get("description", "")))[:200]
                            for a in p.get("args", []))
            out.append("console.%s: %s" % (p.get("type"), args[:400]))
        elif m == "Log.entryAdded":
            e = p.get("entry", {})
            out.append("log.%s: %s %s" % (e.get("level"), e.get("text", "")[:300], e.get("url", "")[:100]))
        elif m == "Runtime.exceptionThrown":
            e = p.get("exceptionDetails", {})
            out.append("EXC: " + str(e.get("text"))[:300])
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t = tab()
    t.call("Runtime.enable")
    t.call("Log.enable")
    t.call("Page.enable")

    print("url:", t.js("location.href"))
    before = t.js("document.body.innerText.length")
    print("текст до:", before)

    # локальный перехват fetch/XHR на случай, если приложение возьмёт window.fetch в момент вызова
    t.js("""(() => {
      window.__netlog = [];
      const origFetch = window.fetch;
      window.fetch = function(...a) {
        const url = typeof a[0] === 'string' ? a[0] : (a[0] && a[0].url) || '';
        const opt = a[1] || {};
        window.__netlog.push({m: (opt.method || 'GET'), u: url, b: (opt.body || '').toString().slice(0, 500)});
        return origFetch.apply(this, a);
      };
      const oOpen = XMLHttpRequest.prototype.open, oSend = XMLHttpRequest.prototype.send;
      XMLHttpRequest.prototype.open = function(m, u, ...rest) {
        this.__m = m; this.__u = u; return oOpen.call(this, m, u, ...rest);
      };
      XMLHttpRequest.prototype.send = function(b) {
        window.__netlog.push({m: this.__m, u: this.__u, b: (b || '').toString().slice(0, 500), xhr: true});
        return oSend.call(this, b);
      };
      return true;
    })()""")

    res = t.js("""(() => {
      const b = [...document.querySelectorAll('button')].find(b => (b.textContent||'').trim() === 'Опубликовать');
      if (!b) return 'нет кнопки';
      b.click();
      return 'clicked';
    })()""")
    print("js click:", res)
    time.sleep(3)
    print("url после:", t.js("location.href"))
    print("текст после:", t.js("document.body.innerText.length"))
    print("кнопки:", t.js("JSON.stringify([...document.querySelectorAll('button')].map(b=>(b.textContent||'').trim()).filter(Boolean).slice(0,30))"))
    print("netlog:", str(t.js("JSON.stringify(window.__netlog||[])" ))[:1500])
    print("диалоги:", t.js("JSON.stringify([...document.querySelectorAll('[role=dialog],[class*=modal],[class*=Modal]')].map(d=>String(d.className).slice(0,90)))")[:800])
    t.shot(ROOT / "shots" / "jsclick.png")
    for line in drain(t, 2.0):
        print(line)


if __name__ == "__main__":
    main()
