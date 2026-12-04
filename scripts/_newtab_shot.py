#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Открыть новую вкладку Chrome по URL и снять скриншот.

    python scripts/_newtab_shot.py <url> <out.png> [wait_seconds]
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def new_tab(url: str) -> dict:
    target = "http://127.0.0.1:%d/json/new?%s" % (cdp.PORT, urllib.parse.quote(url, safe=""))
    req = urllib.request.Request(target, method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        with urllib.request.urlopen(target, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    url, out = sys.argv[1], sys.argv[2]
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 7.0
    info = new_tab(url)
    print("вкладка:", info.get("id"))
    t = cdp.Tab(info["webSocketDebuggerUrl"], timeout=120)
    time.sleep(wait)
    print("url:", t.js("location.href"))
    print("title:", t.js("document.title"))
    print("снимок:", t.shot(Path(out)))
    print("id:", info.get("id"))


if __name__ == "__main__":
    main()
