#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точечная проверка: что реально лежит в студии в «Ожидают публикации»."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CHANNEL = "6b03b148397a0d2ee6fd26d9"
STUDIO = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=pending"

JS = """(async () => {
  const pid = '%s', csrf = window._csrfToken || '';
  const out = {};
  for (const q of ['state=pending&take=100', 'state=scheduled&take=100',
                   'state=draft&take=5']) {
    const r = await fetch('/editor-api/v3/publications?publisherId=' + pid + '&' + q,
                          {headers: {'x-csrf-token': csrf}, credentials: 'include'});
    const txt = await r.text();
    out[q] = {status: r.status, body: txt.slice(0, 600)};
  }
  return JSON.stringify({csrf: !!csrf, url: location.href, out});
})()""" % CHANNEL


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена")
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    t.goto(STUDIO, wait=6)
    print("перешли на:", t.js("location.href"))
    print("csrf:", t.js("!!window._csrfToken"))
    raw = t.js(JS)
    print(raw)


if __name__ == "__main__":
    main()
