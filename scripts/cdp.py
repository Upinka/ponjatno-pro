#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Управление вашим Chrome через DevTools Protocol.

    python scripts/cdp.py tabs
    python scripts/cdp.py open "https://dzen.ru/profile/editor"
    python scripts/cdp.py shot shots/dzen.png
    python scripts/cdp.py js "document.title"
"""

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

import websocket

PORT = 9222
ROOT = Path(__file__).resolve().parent.parent


def http_json(path: str):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (PORT, path), timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def tabs() -> list[dict]:
    return http_json("/json")


class Tab:
    def __init__(self, ws_url: str, timeout: float = 120.0):
        self.ws_url = ws_url
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True)
        self.counter = 0

    def call(self, method: str, **params):
        self.counter += 1
        self.ws.send(json.dumps({"id": self.counter, "method": method, "params": params}))
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == self.counter:
                return data

    def goto(self, url: str, wait: float = 3.0) -> None:
        self.call("Page.enable")
        self.call("Page.navigate", url=url)
        time.sleep(wait)

    def js(self, expression: str):
        res = self.call("Runtime.evaluate", expression=expression, returnByValue=True,
                        awaitPromise=True)
        return res.get("result", {}).get("result", {}).get("value")

    def bring_to_front(self) -> None:
        try:
            self.call("Page.bringToFront")
            self.call("Page.enable")
        except Exception:
            pass

    def wait_js(self, expression: str, timeout: float = 20.0, interval: float = 0.5):
        """Ждёт, пока выражение вернёт истинное значение. Возвращает значение или None."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                val = self.js(expression)
            except Exception:
                val = None
            if val:
                return val
            time.sleep(interval)
        return None

    def click(self, x: float, y: float) -> None:
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y,
                      button="left", clickCount=1)

    def shot(self, path) -> Path:
        """Скриншот вкладки. Каждый кадр снимается через свежее соединение:
        на долгоживущем сокете captureScreenshot иногда не отвечает (окно
        перекрыто/свёрнуто, композитор приостановлен)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        last: Exception | None = None
        for params in ({"format": "png"},
                       {"format": "png", "captureBeyondViewport": True},
                       {"format": "jpeg", "quality": 90}):
            fresh = None
            try:
                fresh = Tab(self.ws_url, timeout=90)
                fresh.call("Page.bringToFront")
                fresh.call("Page.enable")
                time.sleep(0.3)
                res = fresh.call("Page.captureScreenshot", **params)
                data = res.get("result", {}).get("data", "")
                if data:
                    path.write_bytes(base64.b64decode(data))
                    return path
                last = RuntimeError("пустой captureScreenshot: %s" % str(res)[:200])
            except Exception as exc:
                last = exc
            finally:
                if fresh is not None:
                    try:
                        fresh.ws.close()
                    except Exception:
                        pass
        raise RuntimeError("скриншот не получен: %s" % last)


def page_tab() -> Tab:
    items = [t for t in tabs() if t.get("type") == "page"]
    if not items:
        raise SystemExit("нет открытых вкладок Chrome")

    def score(t: dict) -> int:
        url = t.get("url") or ""
        if "dzen.ru/profile/editor" in url:
            return 0
        if "dzen.ru" in url:
            return 1
        if url.startswith("about:"):
            return 9
        return 5

    items.sort(key=score)
    return Tab(items[0]["webSocketDebuggerUrl"])


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return

    command = args[0]
    if command == "tabs":
        for t in tabs():
            print("%-8s %s" % (t.get("type"), t.get("url")[:110]))
        return

    tab = page_tab()
    if command == "open":
        tab.goto(args[1])
        print("открыл:", args[1])
        print("title:", tab.js("document.title"))
    elif command == "shot":
        path = Path(args[1]) if len(args) > 1 else ROOT / "shots" / "screen.png"
        print("снимок:", tab.shot(path))
    elif command == "click":
        tab.click(float(args[1]), float(args[2]))
        print("клик:", args[1], args[2])
    elif command == "js":
        result = tab.js(args[1])
        print(json.dumps(result, ensure_ascii=False)[:2000] if not isinstance(result, str) else result)
    else:
        raise SystemExit("неизвестная команда: " + command)


if __name__ == "__main__":
    main()
