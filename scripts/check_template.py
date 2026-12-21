#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Строгая проверка статьи на соответствие шаблону «Понятно про».

    python scripts/check_template.py <slug>
    python scripts/check_template.py --all-today

Возвращает код 0 при PASS и 1 при FAIL. Пункты:
  объём, число H2, обязательные блоки, цифры с единицами, источники
  (всего и официальные), картинки, вопрос читателю, CTA, фразы-вода,
  отсылка к следующей статье, порядок разделов, дубль темы, требования Дзена
  к заголовку/обложке/лиду/картинкам (card-preview), маркировка рекламы (erid).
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
try:
    from official_sources import OFFICIAL  # noqa: E402
except ImportError:
    import sys as _sys, pathlib as _pl
    _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
    from official_sources import OFFICIAL  # noqa: E402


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

    # --- Дзен: требования к карточке и публикации --------------------------
    # (dzen.ru/help/ru/channel/article.html, requirements/card-preview.html)
    title = (a.title or "").strip()
    if len(title) > 140:
        bad.append("заголовок %d знаков — максимум 140 (Дзен)" % len(title))
    if len(title) < 15:
        bad.append("заголовок %d знаков — Дзен рекомендует 15–25" % len(title))
    if re.search(r"https?://|www\.", title):
        bad.append("в заголовке ссылка — Дзен запрещает")
    if title.count("!") + title.count("?") > 1:
        bad.append("в заголовке больше одного «!»/«?» — Дзен относит это к кликбейту")
    _letters = re.findall(r"[А-ЯЁA-Zа-яёa-z]", title)
    _upper = re.findall(r"[А-ЯЁA-Z]", title)
    if _letters and len(_upper) / len(_letters) > 0.5 and len(_letters) >= 12:
        bad.append("заголовок капсом — Дзен не рекомендует")
    for w in ("шок", "жесть", "вы не поверите", "не поверите", "сенсац", "скандал", "срочно", "ужас"):
        if w in title.lower():
            bad.append("кликбейт в заголовке: «%s»" % w)
    if getattr(a, "rubric", "") == "novosti":
        _lt = title.lower()
        for w in ("сми сообщ", "сообщили сми", "эксперт ", "эксперты", "аналитики", "в сети",
                  "пользователи", "источник сообщ", "стало известно"):
            if w in _lt:
                bad.append("заголовок новости без конкретного источника: «%s»" % w.strip())
        for w in ("главное за день", "что случилось этой ночью", "итоги дня", "дайджест"):
            if w in _lt:
                bad.append("заголовок-дайджест запрещён для новостей: «%s»" % w)
        for w in ("шок", "ужас", "кошмар", "сенсац", "скандал", "возмут", "разгром", "провал", "катастроф"):
            if w in _lt:
                bad.append("оценочное слово в заголовке новости: «%s»" % w)

    # --- реклама и партнёрские ссылки: маркировка (ст. 18.1 ФЗ «О рекламе») ---------
    _lowb = body.lower()
    _erid = bool(re.search(r"(?<![a-z0-9])erid\s*[:=]\s*[a-z0-9]{6,}", _lowb))
    _ad_mentions = (_erid or "партнёрский материал" in _lowb
                    or "партнерский материал" in _lowb or "реферальн" in _lowb)
    _ref_links = re.findall(r"https?://[^\s)]+[?&](?:ref|aff|partner|affiliate|invite|promo)=[^\s)]+", body)
    if kind == "article" and getattr(a, "rubric", "") == "novosti" and (_ad_mentions or _ref_links):
        bad.append("реклама/партнёрские ссылки запрещены в рубрике «Новости» (требования Дзена)")
    if _ad_mentions or _ref_links:
        if not _erid:
            bad.append("реклама без erid — нужна маркировка (ст. 18.1 ФЗ «О рекламе»)")
        if not re.search(r"реклама\s*[.:]", _lowb):
            bad.append("нет пометки «Реклама» рядом с рекламой")
        if not re.search(r"(ооо|ао|пао|инн)\b", _lowb):
            bad.append("не указан рекламодатель (наименование/ИНН)")
    if len(body) > 100000:
        bad.append("текст %d знаков — максимум Дзена 100 000" % len(body))
    _imgs = re.findall(r"!\[([^\]]*)\]\((/static/[^)]+)\)", body)
    if len(_imgs) > 100:
        bad.append("вложений %d — максимум Дзена 100" % len(_imgs))
    try:
        from PIL import Image as _Image
        for _alt, _src in _imgs:
            _f = ROOT / _src.lstrip("/")
            if _f.exists():
                with _Image.open(_f) as _im:
                    if _im.width < 300:
                        bad.append("картинка уже 300 px: %s (%d)" % (_src, _im.width))
            if len(_alt) > 2000:
                bad.append("подпись к картинке длиннее 2000 знаков")
        _cover = getattr(a, "cover", None)
        if _cover:
            _cf = ROOT / "static" / "covers" / _cover
            if _cf.exists():
                with _Image.open(_cf) as _im:
                    if _im.width < 300:
                        bad.append("обложка уже 300 px: %d" % _im.width)
    except Exception:
        pass
    if kind in ("article", "instruction"):
        _blocks = [x.strip() for x in body.split("\n\n") if x.strip()]
        _paras = [x for x in _blocks
                  if not (x.startswith(("#", "!", "|", ">")) or re.match(r"^[-*] |^\d+\. ", x))]
        _lead = re.sub(r"[*_`]", "", _paras[0]) if _paras else ""
        if not (100 <= len(_lead) <= 600):
            bad.append("первый абзац (описание карточки Дзена) %d знаков — нужно 100–600" % len(_lead))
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
