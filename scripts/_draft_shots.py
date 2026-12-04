#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скриншоты 2-3 черновиков с обложками в отдельных вкладках (не трогая текущие)."""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402

CH = "6b03b148397a0d2ee6fd26d9"
EDITOR = "https://dzen.ru/profile/editor/id/%s/%s/edit" % (CH, "%s")
SHOTS = ROOT / "shots"


def browser_ws() -> str:
    return json.loads(urllib.request.urlopen(
        "http://127.0.0.1:9222/json/version", timeout=5).read())["webSocketDebuggerUrl"]


def new_tab(url: str) -> str:
    import websocket
    ws = websocket.create_connection(browser_ws(), timeout=20, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                            "params": {"url": url}}))
        while True:
            data = json.loads(ws.recv())
            if data.get("id") == 1:
                return data["result"]["targetId"]
    finally:
        ws.close()


def close_tab(target_id: str) -> None:
    import websocket
    ws = websocket.create_connection(browser_ws(), timeout=20, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Target.closeTarget",
                            "params": {"targetId": target_id}}))
        ws.recv()
    finally:
        ws.close()


def page_for(target_id: str) -> dict | None:
    for t in cdp.tabs():
        if t.get("type") == "page" and t.get("id") == target_id:
            return t
    return None


def main() -> None:
    pubids = sys.argv[1:]
    if not pubids:
        pubids = ["6b0ac3ddda40f44389b3f06d", "6b095eee2680b012bd2d1027"]
    for pubid in pubids:
        tid = new_tab(EDITOR % pubid)
        time.sleep(7)
        info = page_for(tid)
        if not info:
            print("вкладка не найдена", pubid)
            continue
        t = cdp.Tab(info["webSocketDebuggerUrl"])
        try:
            title = t.js("document.title")
            text = str(t.js("document.body.innerText") or "")
            path = SHOTS / ("draft-%s.png" % pubid[-8:])
            t.shot(path)
            print("%s | %s | %s | %s байт | body: %s" % (
                pubid, title, path.name, path.stat().st_size if path.exists() else 0,
                text[:120].replace("\n", " | ")))
        finally:
            try:
                t.ws.close()
            except Exception:
                pass
            close_tab(tid)


if __name__ == "__main__":
    main()
