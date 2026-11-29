#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полные данные по черновикам и опубликованным: тексты, длины, нормализованные заголовки."""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CH = "6b03b148397a0d2ee6fd26d9"
GET_PUB = "/editor-api/v2/publisher/%s/publication/%s" % (CH, "%s")

FETCH_JS = """(async () => {
  const r = await fetch(%s, {credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken}});
  const t = await r.text();
  return JSON.stringify({status: r.status, body: t.slice(0, 2000000)});
})()"""


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        if "dzen.ru/profile/editor" in u:
            return 0
        if "dzen.ru" in u:
            return 1
        return 9 if u.startswith("about:") else 5

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def get(t: cdp.Tab, path: str) -> dict | None:
    raw = t.js(FETCH_JS % json.dumps(path))
    d = json.loads(raw or "{}")
    if d.get("status") != 200:
        print("!!", path, d.get("status"))
        return None
    try:
        return json.loads(d["body"])
    except Exception:
        return None


def text_of(p: dict) -> str:
    art = ((p.get("content") or {}).get("articleContent") or {})
    try:
        blocks = json.loads(art.get("contentState") or "{}").get("blocks", [])
    except Exception:
        blocks = []
    return "\n".join(b.get("text", "") for b in blocks)


def norm(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'(),.:;!?—–\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t = tab()
    pub_list = get(t, "/editor-api/v3/publications?state=published&pageSize=100&publisherId=%s&view=list" % CH)
    dr_list = get(t, "/editor-api/v3/publications?state=draft&pageSize=100&publisherId=%s&view=list" % CH)
    pubs = (pub_list or {}).get("publications") or []
    drafts = (dr_list or {}).get("drafts") or []
    print("опубликовано:", len(pubs), "черновиков:", len(drafts))

    out_pub, out_draft = [], []

    for p in pubs:
        full = get(t, GET_PUB % p["id"]) or {}
        fp = (full.get("publications") or [{}])[0]
        prev = ((fp.get("content") or {}).get("preview") or p.get("content", {}).get("preview") or {})
        txt = text_of(fp)
        out_pub.append({
            "id": p["id"], "title": (prev.get("title") or "").strip(), "norm": norm(prev.get("title")),
            "snippet": (prev.get("snippet") or "").strip(), "chars": len(txt),
            "head200": norm(txt[:200]), "publishTime": p.get("publishTime"), "addTime": p.get("addTime"),
            "hasImage": bool((prev.get("image") or {}).get("id")),
        })
        time.sleep(0.1)

    for p in drafts:
        full = get(t, GET_PUB % p["id"]) or {}
        fp = (full.get("publications") or [{}])[0]
        prev = ((fp.get("content") or {}).get("preview") or {})
        txt = text_of(fp)
        out_draft.append({
            "id": p["id"], "title": (prev.get("title") or "").strip(), "norm": norm(prev.get("title")),
            "snippet": (prev.get("snippet") or "").strip(), "chars": len(txt),
            "head200": norm(txt[:200]), "modTime": (fp.get("content") or {}).get("modTime"),
            "hasImage": bool((prev.get("image") or {}).get("id")),
        })
        time.sleep(0.1)

    Path(ROOT / "dzen-manual" / "catalog.json").write_text(json.dumps(
        {"published": out_pub, "drafts": out_draft}, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n=== ОПУБЛИКОВАНО ===")
    for p in out_pub:
        print("%s %5d зн. %s" % (p["id"], p["chars"], p["title"][:78]))
    print("\n=== ЧЕРНОВИКИ ===")
    for d in out_draft:
        print("%s %5d зн. cover=%-3s %s" % (d["id"], d["chars"], "да" if d["hasImage"] else "нет", d["title"][:78]))


if __name__ == "__main__":
    main()
