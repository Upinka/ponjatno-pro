#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Эвристический фактчек всей очереди: рискованные цифры vs источники."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "dzen-manual" / "queue.json"
DRAFTS = ROOT / "dzen-manual" / "drafts.json"

NUMBER_RISK = re.compile(
    r"\d[\d\s.,]*\s*(?:%|процент|млрд|млн|тыс|₸|\$|доллар|руб|\bшт\b|предзаказ|реценз|обзор|мисси|код)")
SOURCE_HINT = re.compile(r"источник", re.I)


def article_sources(md_path: Path) -> tuple[int, bool]:
    if not md_path.exists():
        return 0, False
    md = md_path.read_text(encoding="utf-8")
    links = re.findall(r"^\s*[-*]\s*\[[^\]]+\]\([^)]+\)", md, re.M)
    return len(links), bool(SOURCE_HINT.search(md))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    drafts = {d["pubid"]: d for d in json.loads(DRAFTS.read_text(encoding="utf-8"))}

    rows = []
    for r in queue:
        text = drafts.get(r["pubid"], {}).get("text") or ""
        risky = sorted(set(m.group(0).strip() for m in NUMBER_RISK.finditer(text)))
        n_links, has_src = article_sources(ROOT / r["article"]) if r["article"] else (0, False)
        rows.append({
            "pubid": r["pubid"], "title": r["title"], "priority": r["priority"],
            "risky": risky[:12], "risky_count": len(risky),
            "sources_links": n_links, "has_sources_section": has_src,
            "verdict": ("риск: цифры без проверяемых источников"
                        if (risky and n_links == 0) else "ок"),
        })

    rows.sort(key=lambda x: (x["priority"], x["title"]))
    out = ROOT / "dzen-manual" / "factcheck.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    for r in rows:
        print("P%d %-26s link=%-2d src=%-5s %-38s | %s" % (
            r["priority"], r["pubid"], r["sources_links"],
            "да" if r["has_sources_section"] else "нет",
            r["verdict"], ", ".join(r["risky"])[:60]))
    print("\nсохранено:", out)


if __name__ == "__main__":
    main()
