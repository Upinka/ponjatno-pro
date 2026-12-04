#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Быстрая проверка новых статей: знаки, подзаголовки, оценка качества.

    python scripts/_check_new.py [slug ...]
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import build  # noqa: E402
import quality_check  # noqa: E402

WANT = sys.argv[1:]
NEW = {"gta-6-glitchi-i-bagi", "gta-6-oruzhie-i-snaryazhenie", "gta-6-slozhnye-missii",
       "gta-6-ogrableniya-podgotovka", "gta-6-dostizheniya-trofei",
       "gta-6-nastrojki-grafiki-fps", "gta-6-oshibki-novichkov"}

rows = []
for a in build.load_articles():
    if a.slug not in (WANT or NEW):
        continue
    body = a.body_md
    h2 = len(re.findall(r"^## ", body, re.M))
    score, issues = quality_check.check(a)
    rows.append((a.slug, a.kind, len(body), h2, len(a.title), len(a.description), score,
                 [msg for _, msg in issues]))

for slug, kind, chars, h2, tl, dl, score, issues in sorted(rows):
    flag = "OK " if (score >= 80 and 6000 <= chars <= 9000 and 5 <= h2 <= 7) else "!! "
    print("%s%-30s %-8s %5d зн. h2=%d title=%d desc=%d → %d/100"
          % (flag, slug, kind, chars, h2, tl, dl, score))
    for msg in issues:
        print("      •", msg)
