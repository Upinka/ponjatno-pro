#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разведка списка публикаций Дзена: какой запрос отдаёт опубликованные и черновики."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

PAGES = [
    ("published", "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"),
    ("drafts", "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"),
]


def free_tab() -> cdp.Tab:
    """Берём вкладку about:blank, чтобы не трогать вкладку с капчей."""
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    blanks = [t for t in pages if (t.get("url") or "").startswith("about:")]
    chosen = blanks[0] if blanks else pages[-1]
    print("рабочая вкладка:", chosen.get("url"))
    return cdp.Tab(chosen["webSocketDebuggerUrl"])


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t = free_tab()
    t.call("Page.enable")
    t.call("Network.enable")

    for label, url in PAGES:
        print("\n=== %s: %s" % (label, url))
        t.call("Page.navigate", url=url)
        time.sleep(6)

        # собираем запросы, связанные со списком
        t.ws.settimeout(0.7)
        found = []
        deadline = time.time() + 6
        while time.time() < deadline:
            try:
                d = json.loads(t.ws.recv())
            except Exception:
                continue
            if d.get("method") == "Network.responseReceived":
                r = d["params"]["response"]
                if "editor-api" in r["url"] and ("publication" in r["url"] or "publisher" in r["url"]):
                    found.append((r["url"], d["params"]["requestId"], r["status"]))
        for u, rid, st in found:
            print(" %s %s" % (st, u[:180]))

        # пробуем прочитать тело последнего списка
        for u, rid, st in found:
            if u.rstrip("/").endswith("publications") or "publications?" in u:
                try:
                    body = t.call("Network.getResponseBody", requestId=rid)
                    txt = body["result"]["body"]
                    path = ROOT / "shots" / ("list-%s.json" % label)
                    path.write_text(txt, encoding="utf-8")
                    data = json.loads(txt)
                    items = data.get("publications") or data.get("items") or []
                    print("  -> тело сохранено:", path, "| элементов:", len(items))
                    if items:
                        print("  пример:", json.dumps(
                            {k: items[0].get(k) for k in ("id", "status")}, ensure_ascii=False)[:200])
                        print("  title:", ((items[0].get("content") or {}).get("preview") or {}).get("title", "")[:80])
                except Exception as exc:
                    print("  не прочитать тело:", exc)


if __name__ == "__main__":
    main()
