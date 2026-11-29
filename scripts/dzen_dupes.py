#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сравнение черновиков Дзена с опубликованным: поиск дублей."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CH = "6b03b148397a0d2ee6fd26d9"
LIST = ("/editor-api/v3/publications?state=%s&pageSize=100&publisherId=" + CH + "&view=list")

FETCH_JS = """(async () => {
  const r = await fetch(%s, {credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken}});
  const t = await r.text();
  return JSON.stringify({status: r.status, body: t.slice(0, 3000000)});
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


def norm(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'(),.:;!?—–\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_list(t: cdp.Tab, state: str) -> dict:
    raw = t.js(FETCH_JS % json.dumps(LIST % state))
    d = json.loads(raw or "{}")
    if d.get("status") != 200:
        print("ошибка списка", state, d.get("status"), d.get("body", "")[:300])
        return {}
    return json.loads(d["body"])


def titles(items: list[dict]) -> list[dict]:
    out = []
    for p in items:
        prev = (p.get("content") or {}).get("preview") or {}
        out.append({
            "id": p.get("id"),
            "status": p.get("status"),
            "title": (prev.get("title") or p.get("title") or "").strip(),
            "snippet": (prev.get("snippet") or "").strip(),
            "titleForUrl": p.get("titleForUrl") or "",
            "addTime": p.get("addTime"),
            "publishTime": p.get("publishTime"),
            "hasImage": bool((prev.get("image") or {}).get("id")),
        })
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t = tab()
    pub = fetch_list(t, "published")
    dr = fetch_list(t, "draft")

    published = titles(pub.get("publications") or [])
    drafts = titles(dr.get("drafts") or [])
    counters = dr.get("publicationCounters") or {}
    print("опубликовано:", len(published), "| черновиков:", len(drafts))
    print("счётчики:", json.dumps(counters, ensure_ascii=False)[:300])

    Path(ROOT / "shots" / "published-list.json").write_text(
        json.dumps(published, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(ROOT / "shots" / "drafts-list.json").write_text(
        json.dumps(drafts, ensure_ascii=False, indent=1), encoding="utf-8")

    pub_by_norm = {}
    for p in published:
        pub_by_norm.setdefault(norm(p["title"]), []).append(p)

    print("\n=== ЧЕРНОВИКИ, СОВПАДАЮЩИЕ С ОПУБЛИКОВАННЫМ ===")
    dupes = []
    for d in drafts:
        n = norm(d["title"])
        hits = pub_by_norm.get(n) or []
        if not hits:
            # частичное совпадение по первым словам
            for pn, plist in pub_by_norm.items():
                if n and pn and (n.startswith(pn[:40]) or pn.startswith(n[:40])):
                    hits = plist
                    break
        if hits:
            dupes.append((d, hits))
            print("* %s | %s" % (d["id"], d["title"][:70]))
            for h in hits:
                print("    = опубликовано %s (%s)" % (h["id"], h["title"][:60]))
    print("совпадений:", len(dupes))

    print("\n=== ДУБЛИ СРЕДИ ЧЕРНОВИКОВ ===")
    groups: dict[str, list[dict]] = {}
    for d in drafts:
        groups.setdefault(norm(d["title"]), []).append(d)
    for n, g in groups.items():
        if len(g) > 1:
            print("* %s:" % n[:60])
            for d in g:
                print("    %s | %s" % (d["id"], d["title"][:60]))

    Path(ROOT / "dzen-manual" / "dupes.json").write_text(json.dumps(
        [{"draft": d, "published": h} for d, h in dupes], ensure_ascii=False, indent=1),
        encoding="utf-8")

    print("\n=== ОПУБЛИКОВАНО (заголовки) ===")
    for p in sorted(published, key=lambda x: x["addTime"] or 0):
        print("  %s %s | %s" % (p["id"], (p["publishTime"] or "")[:10], p["title"][:75]))


if __name__ == "__main__":
    main()
