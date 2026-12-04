#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Быстрый помощник: работать с конкретной вкладкой Chrome по подстроке URL.

    python scripts/_probe_tab.py <url-substr> js "<expr>"
    python scripts/_probe_tab.py <url-substr> open "<url>"
    python scripts/_probe_tab.py <url-substr> shot <path>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def pick(sub: str) -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    hits = [t for t in pages if sub in (t.get("url") or "")]
    chosen = (hits or pages)[0]
    print("# tab:", (chosen.get("url") or "")[:140])
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sub, cmd = sys.argv[1], sys.argv[2]
    t = pick(sub)
    if cmd == "js":
        val = t.js(sys.argv[3])
        print(val if isinstance(val, str) else json.dumps(val, ensure_ascii=False))
    elif cmd == "open":
        t.goto(sys.argv[3], wait=float(sys.argv[4]) if len(sys.argv) > 4 else 3.0)
        print("url:", t.js("location.href"))
        print("title:", t.js("document.title"))
    elif cmd == "shot":
        print(t.shot(Path(sys.argv[3])))
    elif cmd == "net":
        # net <seconds> [clicktext]
        seconds = float(sys.argv[3])
        click_text = sys.argv[4] if len(sys.argv) > 4 else None
        print(json.dumps(collect(t, seconds, click_text), ensure_ascii=False, indent=1)[:60000])


def collect(t: cdp.Tab, seconds: float, click_text: str | None) -> list[dict]:
    t.call("Network.enable")
    t.call("Page.enable")
    if click_text:
        raw = t.js(
            "(() => { const b=[...document.querySelectorAll('button,a,[role=button]')]"
            ".filter(b=>(b.textContent||'').trim()===%s);"
            " if(!b.length) return ''; const r=b[0].getBoundingClientRect();"
            " return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2}); })()"
            % json.dumps(click_text))
        if raw:
            info = json.loads(raw)
            print("# click:", click_text, info)
            t.call("Input.dispatchMouseEvent", type="mouseMoved", x=info["x"], y=info["y"])
            t.call("Input.dispatchMouseEvent", type="mousePressed", x=info["x"], y=info["y"],
                   button="left", clickCount=1)
            t.call("Input.dispatchMouseEvent", type="mouseReleased", x=info["x"], y=info["y"],
                   button="left", clickCount=1)
        else:
            print("# кнопка не найдена:", click_text)
    events: list[dict] = []
    deadline = __import__("time").time() + seconds
    t.ws.settimeout(1.0)
    while __import__("time").time() < deadline:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        m = data.get("method", "")
        p = data.get("params") or {}
        if m == "Network.requestWillBeSent":
            req = p.get("request") or {}
            url = req.get("url") or ""
            if "/api/" in url or "/editor" in url:
                events.append({"kind": "req", "id": p.get("requestId"), "method": req.get("method"),
                               "url": url, "body": (req.get("postData") or "")[:4000]})
        elif m == "Network.responseReceived":
            resp = p.get("response") or {}
            url = resp.get("url") or ""
            if "/api/" in url or "/editor" in url:
                events.append({"kind": "resp", "id": p.get("requestId"), "status": resp.get("status"),
                               "url": url})
    return events


if __name__ == "__main__":
    main()
