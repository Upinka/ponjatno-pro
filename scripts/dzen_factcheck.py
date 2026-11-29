#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Фактчек-разведка: цифры в черновике vs источники в статье сайта."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "dzen-manual" / "queue.json"

NUM_RE = re.compile(r"(?<![\w])(\d[\d\s.,]*\s*(?:%|млрд|млн|тыс|процент\w*|дн\w*|год\w*|час\w*|минут\w*|раз\w*)?)")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rows = json.loads(QUEUE.read_text(encoding="utf-8"))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    max_priority = int(sys.argv[2]) if len(sys.argv) > 2 else 0

    for r in rows:
        if r["priority"] > max_priority:
            continue
        if limit <= 0:
            break
        limit -= 1
        print("=" * 78)
        print(r["pubid"], "|", r["title"])
        print("статья:", r["article"])
        text = ""
        drafts = json.loads((ROOT / "dzen-manual" / "drafts.json").read_text(encoding="utf-8"))
        for d in drafts:
            if d["pubid"] == r["pubid"]:
                text = d["text"]
                break
        print("--- ТЕКСТ ЧЕРНОВИКА ---")
        print(text[:2500])
        if r["article"]:
            md = (ROOT / r["article"]).read_text(encoding="utf-8")
            print("--- ИСТОЧНИКИ В СТАТЬЕ ---")
            src = re.findall(r"^\s*[-*]\s*\[([^\]]+)\]\(([^)]+)\)", md, re.M)
            for name, url in src:
                print("  ", name[:60], "->", url[:90])
            if not src:
                print("   (нет списка источников)")
        print()


if __name__ == "__main__":
    main()
