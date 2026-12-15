#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Редакторская вычитка: короткий список статей, которым нужна правка.

    python scripts/editorial_review.py            # последние 3 дня
    python scripts/editorial_review.py --days 7
    python scripts/editorial_review.py --all      # все статьи

Показывает не только оценку гейта, но и признаки, которые нельзя
посчитать формулой: есть ли вопрос читателю, ссылки на первоисточники,
картинки, вода, длина, расчёт. Служит списком для ручной редактуры.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
import quality_check as qc  # noqa: E402

WATER = ["важно отметить", "в современном мире", "стоит отметить", "не секрет",
         "как известно", "в заключение", "играет важную роль", "на сегодняшний день"]
OFFICIAL = ("gov.ru", "garant.ru", "rg.ru", "cbr.ru", "kremlin.ru", "consultant.ru",
            "sfr.gov.ru", "nalog.gov.ru", "minpromtorg.gov.ru", "minstroyrf.gov.ru",
            "mos.ru", "duma.gov.ru")


def review(a) -> list[str]:
    notes = []
    body = a.body_md
    low = body.lower()
    score, issues = qc.check(a)

    if a.kind != "note":
        if len(body) < 9000:
            notes.append("мало объёма: %d зн. (нужно 9000+)" % len(body))
        nums = len(re.findall(r"\d[\d\u00a0\s]{0,9}(?:тыс|млн|млрд|руб|%|₽|кв|дн|год|лет|шт)", body))
        if nums < 8:
            notes.append("цифр с единицами: %d (нужно 8+)" % nums)
        links = re.findall(r"https?://[^\s)]+", body)
        off = sum(1 for u in links if any(d in u for d in OFFICIAL))
        if off < 2:
            notes.append("первоисточников: %d (нужно 2+)" % off)
        if not re.search(r"(например|пример|расч[её]т|посчитаем|считаем)", low):
            notes.append("нет примера или расчёта")
        if "## итог" not in low:
            notes.append("нет раздела «Итог»")
    if not re.search(r"!(?!\[)[^\n]{0,40}\?|комментари|напишите|поделитесь", low):
        notes.append("нет вопроса читателю (для комментариев)")
    img = bool(re.search(r"!\[", body))
    if a.kind != "note" and not img:
        notes.append("нет картинки в теле")
    water = [w for w in WATER if w in low]
    if water:
        notes.append("вода: " + ", ".join(water[:2]))
    return score, notes


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()

    arts = build.load_articles()
    if not a.all:
        cutoff = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))) - dt.timedelta(days=a.days)
        arts = [x for x in arts if x.date >= cutoff]
    rows = []
    for x in sorted(arts, key=lambda z: z.date, reverse=True):
        score, notes = review(x)
        rows.append((score, x, notes))

    need = [(s, x, n) for s, x, n in rows if n]
    print("Проверено статей: %d | требуют вычитки: %d" % (len(rows), len(need)))
    print()
    if not need:
        print("Замечаний нет — все материалы проходят по признакам.")
    for s, x, notes in need[:40]:
        print("%3d  %-40s  %s" % (s, x.slug, x.kind))
        print("     %s" % x.title[:78])
        for n in notes:
            print("       - " + n)
        print()
    if len(need) > 40:
        print("... и ещё %d" % (len(need) - 40))


if __name__ == "__main__":
    main()
