#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Открывает экран капчи в ОТДЕЛЬНОМ окне Chrome (для удалённого подтверждения).

    python scripts/open_captcha_window.py <pubid>
    python scripts/open_captcha_window.py <pubid> --url "<ссылка на капчу>"
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

import websocket

CHANNEL = "6b03b148397a0d2ee6fd26d9"
EDITOR = "https://dzen.ru/profile/editor/id/%s/%s/edit"


def open_window(url: str) -> str | None:
    ver = json.loads(urllib.request.urlopen(
        "http://127.0.0.1:9222/json/version", timeout=5).read())
    ws = websocket.create_connection(ver["webSocketDebuggerUrl"], timeout=20,
                                     suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                            "params": {"url": url, "newWindow": True,
                                       "width": 1440, "height": 960}}))
        while True:
            data = json.loads(ws.recv())
            if data.get("id") == 1:
                return data.get("result", {}).get("targetId")
    finally:
        ws.close()
    return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    pubid = args[0] if args else ""
    url = EDITOR % (CHANNEL, pubid) if pubid else "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"
    if "--url" in args:
        url = args[args.index("--url") + 1]

    target = open_window(url)
    time.sleep(4)
    print("окно открыто:", bool(target), "| url:", url)
    sys.exit(0 if target else 1)


if __name__ == "__main__":
    main()
