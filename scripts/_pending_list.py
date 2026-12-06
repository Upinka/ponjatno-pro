#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Надёжно перечисляет отложенные публикации: разбирает любой конверт ответа."""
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
  const r = await fetch('/editor-api/v3/publications?publisherId=' + pid +
                        '&state=pending&take=100&pageSize=100&view=list',
                        {headers: {'x-csrf-token': csrf}, credentials: 'include'});
  const txt = await r.text();
  if (!r.ok) return JSON.stringify({status: r.status, body: txt.slice(0, 300)});
  const d = JSON.parse(txt);
  const list = d.publications || d.items || d.drafts || [];
  return JSON.stringify({status: r.status, keys: Object.keys(d), count: list.length,
    first: list[0] ? Object.keys(list[0]) : [],
    items: list.map(p => ({id: p.id || '',
      title: p.titleForUrl || p.title || (p.content && p.content.title) || '',
      pub: p.publishTime || '', req: p.requestedPublishTime || '',
      pd: p.privateData || {}}))});
})()""" % CHANNEL


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    t.goto(STUDIO, wait=5)
    raw = json.loads(t.js(JS) or "{}")
    print("http:", raw.get("status"), "| конверт:", raw.get("keys"),
          "| полей в первом:", raw.get("first"))
    items = raw.get("items") or []
    print("всего отложенных:", len(items))
    for it in items:
        pd = it.get("pd") or {}
        when = (it.get("req") or it.get("pub") or pd.get("requestedPublishTime")
                or pd.get("publishTime") or "")
        status = pd.get("status") or ""
        print("  %-22s %-18s %s" % (str(when)[:19], status, it.get("title")))


if __name__ == "__main__":
    main()
