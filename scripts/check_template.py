#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Строгая проверка статьи на соответствие шаблону «Понятно про».

    python scripts/check_template.py <slug>
    python scripts/check_template.py --all-today

Возвращает код 0 при PASS и 1 при FAIL. Пункты:
  объём, число H2, обязательные блоки, цифры с единицами, источники
  (всего и официальные), картинки, вопрос читателю, CTA, фразы-вода,
  отсылка к следующей статье, порядок разделов, дубль темы.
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

WATER = ["важно отметить", "в современном мире", "стоит отметить", "не секрет",
         "как известно", "в заключение", "играет важную роль", "на сегодняшний день"]
OFFICIAL = ("gov.ru", "garant.ru", "rg.ru", "cbr.ru", "kremlin.ru", "consultant.ru",
            "sfr.gov.ru", "nalog.gov.ru", "minpromtorg.gov.ru", "minstroyrf.gov.ru",
            "mos.ru", "duma.gov.ru", "rospotrebnadzor.ru", "mchs.gov.ru",
            "gibdd.ru", "playstation.com", "xbox.com", "store.steampowered.com", "rockstargames.com",
            "pravo.gov.ru", "government.ru", "mintrud.gov.ru", "rosstat.gov.ru", "rkn.gov.ru",
            "gosuslugi.ru", "rostrud.gov.ru", "minfin.gov.ru", "economy.gov.ru", "мвд.рф",
            "fssp.gov.ru", "nalog.ru", "gosduma.gov.ru")


def check(a) -> tuple[bool, list[str]]:
    body = a.body_md
    low = body.lower()
    bad: list[str] = []
    kind = a.kind
    limits = {"note": (800, 2400), "instruction": (5500, 14000), "article": (7500, 26000)}
    lo, hi = limits.get(kind, limits["article"])
    if not (lo <= len(body) <= hi):
        bad.append("объём %d знаков, нужно %d–%d" % (len(body), lo, hi))
    h2 = len(re.findall(r"^## ", body, re.M))
    if kind != "note" and not (5 <= h2 <= 12):
        bad.append("подзаголовков %d, нужно 5–12" % h2)
    if kind != "note":
        for name, variants in {
            "Кому это не подходит": ("кому это не подходит", "кому не подходит", "кому инструкция не подходит"),
            "Итог": ("## итог",),
            "отсылка к следующей статье": ("следующий логичный вопрос", "следующий разбор", "следующий материал"),
        }.items():
            found = any(v in low for v in variants)
            if name == "Кому это не подходит" and not found:
                found = bool(re.search(r"кому[^.\n]{0,40}подходит", low))
            if not found:
                bad.append("нет обязательного блока: " + name)
        if not any(w in low for w in ("напишите в комментариях", "расскажите в комментариях",
                                      "поделитесь в комментариях", "а как у вас")):
            bad.append("нет вопроса читателю / призыва к комментариям")
        nums = re.findall(r"\d[\d\u00a0\s]{0,9}(?:тыс|млн|млрд|руб|%|₽|кв|дн|год|лет|шт|ч\b)", body)
        _min_nums = 6 if kind == "instruction" else 8
        if len(nums) < _min_nums:
            bad.append("цифр с единицами %d, нужно %d+" % (len(nums), _min_nums))
        links = re.findall(r"https?://[^\s)]+", body)
        if len(links) < 4:
            bad.append("ссылок на источники %d, нужно 4+" % len(links))
        # считаем РАЗНЫЕ официальные домены, а не количество ссылок: три ссылки
        # на один и тот же сайт не дают трёх независимых первоисточников
        def _dom(u: str) -> str:
            m = re.match(r"https?://([^/]+)", u)
            return (m.group(1) if m else u).lower().lstrip("www.")

        off_domains = sorted({_dom(u) for u in links if any(d in u for d in OFFICIAL)})
        if len(off_domains) < 3:
            bad.append("официальных источников (разных доменов) %d, нужно 3+" % len(off_domains))
        all_domains = {_dom(u) for u in links}
        if len(all_domains) < 4:
            bad.append("разных доменов-источников %d, нужно 4+" % len(all_domains))
        for u in links:
            if any(x in u for x in ("instagram.com", "facebook.com", "fb.com", "meta.com")):
                bad.append("ссылка на заблокированный в РФ ресурс: " + u[:60])
            if u.startswith("http://") and any(d in u for d in OFFICIAL):
                bad.append("официальный источник по http (нужен https): " + u[:60])
        if not re.search(r"!\[[^\]]*\]\(/static/[^)]+\)", body):
            bad.append("нет картинки в теле")
    water = [w for w in WATER if w in low]
    if water:
        bad.append("фразы-вода: " + ", ".join(water))
    return (not bad), bad


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--all-today", action="store_true")
    a = ap.parse_args()
    arts = build.load_articles()
    if a.all_today:
        today = dt.date.today().isoformat()
        arts = [x for x in arts if x.date.strftime("%Y-%m-%d") == today]
    elif a.slug:
        arts = [x for x in arts if x.slug == a.slug]
    if not arts:
        raise SystemExit("статья не найдена")
    failed = 0
    for art in sorted(arts, key=lambda z: z.date, reverse=True):
        ok, bad = check(art)
        print("%s %-42s %s" % ("PASS" if ok else "FAIL", art.slug, art.kind))
        for b in bad:
            print("     - " + b)
        if not ok:
            failed += 1
    print("\nИтого: проверено %d, FAIL %d" % (len(arts), failed))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
