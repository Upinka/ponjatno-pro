#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разведка внутреннего API редактора Дзена.

    python scripts/dzen_api_probe.py net <url> [seconds]
        открыть url, собрать XHR/fetch запросы (URL + метод + статус)
    python scripts/dzen_api_probe.py clicknet <url> [seconds]
        открыть url, нажать «Опубликовать», собрать запросы + тела ответов
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"


def tab() -> cdp.Tab:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    chosen = (dzen or tabs)[0]
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


def collect_net(t: cdp.Tab, url: str, seconds: float, click_publish: bool) -> list[dict]:
    t.call("Page.enable")
    t.call("Network.enable")
    t.call("Page.navigate", url=url)
    time.sleep(3)

    # старт записи
    t.ws.send(json.dumps({"id": 9000, "method": "Network.clearStatus"}))
    deadline = time.time() + seconds
    if click_publish:
        time.sleep(2)
        raw = t.js("(() => { const b = [...document.querySelectorAll('button')]"
                   ".find(b => (b.textContent||'').trim() === 'Опубликовать');"
                   " if (!b) return ''; const r = b.getBoundingClientRect();"
                   " return JSON.stringify({x: r.x + r.width/2, y: r.y + r.height/2}); })()")
        info = json.loads(raw) if raw else None
        if info:
            t.call("Input.dispatchMouseEvent", type="mouseMoved", x=info["x"], y=info["y"])
            time.sleep(0.3)
            t.call("Input.dispatchMouseEvent", type="mousePressed", x=info["x"],
                   y=info["y"], button="left", clickCount=1)
            time.sleep(0.12)
            t.call("Input.dispatchMouseEvent", type="mouseReleased", x=info["x"],
                   y=info["y"], button="left", clickCount=1)
            print("клик по Опубликовать в", info)
        else:
            print("кнопка Опубликовать не найдена")

    events = []
    t.ws.settimeout(1.0)
    while time.time() < deadline:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        method = data.get("method", "")
        if method in ("Network.requestWillBeSent", "Network.responseReceived"):
            p = data["params"]
            if method == "Network.requestWillBeSent":
                req = p["request"]
                if "/api/" in req["url"] or "media-api" in req["url"] or "/editor" in req["url"]:
                    events.append({"id": p["requestId"], "kind": "req", "method": req["method"],
                                   "url": req["url"], "post": (req.get("postData") or "")[:1200],
                                   "ts": p["timestamp"]})
            else:
                resp = p["response"]
                if "/api/" in resp["url"] or "media-api" in resp["url"]:
                    events.append({"id": p["requestId"], "kind": "resp",
                                   "status": resp["status"], "url": resp["url"],
                                   "mime": resp.get("mimeType"), "ts": p["timestamp"]})
    return events


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    command = args[0]
    url = args[1] if len(args) > 1 else None
    if not url:
        raise SystemExit("нужен url")
    seconds = float(args[2]) if len(args) > 2 else 15.0

    t = tab()
    events = collect_net(t, url, seconds, click_publish=(command == "clicknet"))

    seen = set()
    for e in events:
        key = (e.get("url"), e.get("method"), e.get("status"))
        if key in seen:
            continue
        seen.add(key)
        if e["kind"] == "req":
            print("REQ  %-6s %s" % (e["method"], e["url"]))
            if e["post"]:
                print("     body:", e["post"].replace("\n", " ")[:800])
        else:
            print("RESP %s %s" % (e["status"], e["url"]))
    t.shot(ROOT / "shots" / ("api-%s.png" % command))


if __name__ == "__main__":
    main()
