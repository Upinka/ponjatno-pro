#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сопоставление черновиков Дзена со статьями сайта + очередь по приоритетам."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "dzen-manual" / "drafts.json"

RUBRIC_PRIORITY = {
    "igry": 0,
    "karta-i-put": 1,
    "dom-i-byt": 1,
    "ii-instrumenty": 2,
    "rabota-i-dohod": 3,
    "muzyka": 3,
}


def parse_front(text: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    data = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip()
    return data


def norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[«»\"'(),.:;!?—–-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_articles() -> list[dict]:
    out = []
    for path in sorted((ROOT / "content").rglob("*.md")):
        fm = parse_front(path.read_text(encoding="utf-8"))
        if not fm.get("title"):
            continue
        out.append({
            "path": str(path.relative_to(ROOT)),
            "rubric": path.parent.name,
            "slug": fm.get("slug") or path.stem,
            "title": fm.get("title", ""),
            "tags": fm.get("tags", ""),
            "cover": fm.get("cover", ""),
            "status": fm.get("status", ""),
            "kind": fm.get("kind", ""),
            "norm": norm(fm.get("title", "")),
        })
    return out


def match(draft_title: str, articles: list[dict]) -> dict | None:
    n = norm(draft_title)
    best = None
    best_ratio = 0.0
    for a in articles:
        at = a["norm"]
        if not at:
            continue
        if at == n:
            return a
        # коэффициент пересечения слов
        w1, w2 = set(n.split()), set(at.split())
        if not w1 or not w2:
            continue
        ratio = len(w1 & w2) / max(len(w1), len(w2))
        if ratio > best_ratio:
            best_ratio, best = ratio, a
    if best_ratio >= 0.55:
        b = dict(best)
        b["ratio"] = round(best_ratio, 2)
        return b
    return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    drafts = json.loads(DRAFTS.read_text(encoding="utf-8"))
    articles = load_articles()
    print("статей на сайте:", len(articles))

    rows = []
    for d in drafts:
        a = match(d["title"], articles)
        rows.append({
            "pubid": d["pubid"],
            "title": d["title"],
            "chars": d["chars"],
            "cover_id": d["cover_id"],
            "draft_tags": d["tags"],
            "article": a["path"] if a else None,
            "slug": a["slug"] if a else None,
            "tags": a["tags"] if a else "",
            "cover": a["cover"] if a else "",
            "rubric": a["rubric"] if a else "",
            "priority": RUBRIC_PRIORITY.get(a["rubric"], 9) if a else 9,
        })

    rows.sort(key=lambda r: (r["priority"], r["title"]))
    out = ROOT / "dzen-manual" / "queue.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    cur = None
    for r in rows:
        if r["priority"] != cur:
            cur = r["priority"]
            print("\n=== приоритет %d ===" % cur)
        print("%-26s %5d зн. cover=%-3s %-16s %s" % (
            r["pubid"], r["chars"], "да" if r["cover_id"] else "НЕТ",
            (r["article"] or "БЕЗ ПАРЫ")[:16], r["title"][:58]))
        if r["article"]:
            print("      теги: %s | обложка: %s" % (r["tags"][:60], r["cover"]))
    print("\nсохранено:", out)


if __name__ == "__main__":
    main()
