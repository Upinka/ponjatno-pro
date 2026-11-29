#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Формирует список «на доработку»: цифры без источников + нет обложки."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAN = ROOT / "dzen-manual"


def main() -> None:
    rows = json.loads((MAN / "factcheck.json").read_text(encoding="utf-8"))
    drafts = {d["pubid"]: d for d in json.loads((MAN / "drafts.json").read_text(encoding="utf-8"))}
    out = []
    for r in rows:
        problems = []
        if r["verdict"].startswith("риск"):
            problems.append("цифры без проверяемых источников: " + ", ".join(r["risky"][:6]))
        d = drafts.get(r["pubid"]) or {}
        if not d.get("cover_id") and not r.get("cover"):
            problems.append("нет обложки")
        if problems:
            out.append({
                "pubid": r["pubid"], "title": r["title"], "slug": r.get("slug"),
                "article": r.get("article"), "cover_file": r.get("cover"),
                "problems": problems,
            })
    (MAN / "rework.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("на доработку:", len(out), "из", len(rows))
    for r in out:
        print("-", r["pubid"], "|", r["title"][:55], "|", "; ".join(r["problems"])[:90])


if __name__ == "__main__":
    main()
