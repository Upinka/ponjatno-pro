#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Анализ дублей: сходство текстов черновиков и опубликованных."""

from __future__ import annotations

import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "dzen-manual" / "catalog.json"


def norm(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[^а-яa-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a[:600], b[:600]).ratio()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    data = json.loads(CAT.read_text(encoding="utf-8"))
    pub, drafts = data["published"], data["drafts"]

    threshold = float(sys.argv[1]) if len(sys.argv) > 1 else 0.45
    pairs = []
    for d in drafts:
        for p in pub:
            r = ratio(norm(d["head200"]), norm(p["head200"]))
            rt = ratio(d["norm"], p["norm"])
            score = max(r, rt)
            if score >= threshold:
                pairs.append((score, r, rt, d, p))

    pairs.sort(key=lambda x: -x[0])
    print("пар с сходством >= %.2f: %d\n" % (threshold, len(pairs)))
    for score, r, rt, d, p in pairs:
        print("СХОДСТВО %.2f (текст %.2f, заголовок %.2f)" % (score, r, rt))
        print("  черновик  %s %5d зн. %s" % (d["id"], d["chars"], d["title"][:70]))
        print("  опубликов. %s %5d зн. %s" % (p["id"], p["chars"], p["title"][:70]))
        print("  draft head:", norm(d["head200"])[:110])
        print("  pub   head:", norm(p["head200"])[:110])
        print()

    out = ROOT / "dzen-manual" / "similar.json"
    out.write_text(json.dumps([
        {"score": round(s, 3), "text_ratio": round(r, 3), "title_ratio": round(rt, 3),
         "draft": d["id"], "draft_title": d["title"], "draft_chars": d["chars"],
         "published": p["id"], "published_title": p["title"], "published_chars": p["chars"]}
        for s, r, rt, d, p in pairs], ensure_ascii=False, indent=1), encoding="utf-8")
    print("сохранено:", out)


if __name__ == "__main__":
    main()
