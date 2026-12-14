#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Недельное пополнение банка тем по новостному фону.

    python scripts/add_trend_topics.py

Пак тем собран по новостям недели 8–14 декабря 2026 года:
инвестиционная надбавка к тарифам ЖКХ, ремонт лифтовых шахт за счёт фонда капремонта,
новые правила платных медуслуг, самозанятые с доходом ниже МРОТ и новые правила
микрозаймов для них, индексация зарплат бюджетников на 6,8% с января,
GPT-6.3 Astra с пониманием звука и видео, реестр российских ИИ-моделей весной 2027,
найденные ИИ уязвимости шифрования, сутки на оплату штрафов для машин с иностранными
номерами и уведомления о расторжении ОСАГО через Госуслуги.

Скрипт идемпотентный: существующие slug (в плане или в content/) пропускаются,
старые темы не меняются. Метки: trend (актуально сейчас), season (сезонное).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "content-plan.json"
CONTENT = ROOT / "content"

RUBRICS = {"rabota-i-dohod", "ii-instrumenty", "dom-i-byt", "karta-i-put"}
TAGS = {"trend", "season"}
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# (slug, title, rubric, angle, tag)
TREND_PACK_2026_12_14 = [
    # работа и доход
    ("samozanyatye-menshe-mrot", "Самозанятые в среднем 32 000 ₽: почему больше половины ниже МРОТ", "rabota-i-dohod",
     "откуда средний доход 32 тысячи, кто в группе риска и как посчитать свою ставку против МРОТ 28 935", "trend"),
    ("mikrozajm-samozanyatom-2027", "Микрозайм самозанятому: новые правила с 2027 года", "rabota-i-dohod",
     "какие займы теперь идут по правилам потребкредитования, что проверить в договоре и чем грозит просрочка", "trend"),
    ("byudzhetniki-indeksaciya-2027", "Бюджетникам индексация 6,8% с января 2027: кому прибавят", "rabota-i-dohod",
     "кому индексируют с 1 января, кому +4% с октября, как проверить прибавку в расчётке", "trend"),

    # ИИ и инструменты
    ("gpt-6-3-astra-audio-video", "GPT-6.3 Astra: звук и видео напрямую, задачи на сутки", "ii-instrumenty",
     "что даёт встроенное понимание аудио и видео, режим непрерывной работы и где это пригодится в быту", "trend"),
    ("reestr-ii-modelej-2027", "Реестр российских ИИ-моделей с 1 марта 2027: что изменится", "ii-instrumenty",
     "чем суверенная модель отличается от национальной, как выбрать сервис и что будет с привычными", "trend"),
    ("ii-vzlomal-shifrovanie", "ИИ нашёл дыры в шифровании: что сделать со своими паролями", "ii-instrumenty",
     "какие системы уязвимы, как обновить пароли и включить двухфакторную защиту без паники", "trend"),

    # дом и быт
    ("investnadbavka-zhkh-2027", "Инвестнадбавка в квитанции ЖКХ: за что теперь доплатим", "dom-i-byt",
     "что такое целевая надбавка на ремонт сетей, сколько добавится и как проверить начисление", "trend"),
    ("platnye-meduslugi-2026", "Платные медуслуги по новым правилам: что проверить в договоре", "dom-i-byt",
     "перечень услуг в лицензии, договор через приложение, анонимные услуги без паспорта и что запрещено", "trend"),
    ("lifty-kapremont-shakhty", "Капремонт лифтовых шахт: что теперь оплатит фонд", "dom-i-byt",
     "что можно ремонтировать за счёт фонда капремонта и как оформить решение собственникам", "trend"),
    ("vozvrat-novogodnih-podarkov", "Возврат новогодних подарков и билетов: что можно сдать", "dom-i-byt",
     "какие товары подлежат возврату, сроки и что не примут обратно после праздников", "season"),

    # авто и путь
    ("shtrafy-inostrannye-nomera-2027", "Штрафы для машин с иностранными номерами: сутки на оплату", "karta-i-put",
     "что предлагает законопроект, когда может заработать и чем грозит задержание машины", "trend"),
    ("osago-rastorzhenie-gosuslugi", "ОСАГО расторгли без вас: как узнать через Госуслуги", "karta-i-put",
     "уведомления о расторжении полиса страховщиком с 2027 года и что делать, если полис аннулировали", "trend"),
]


def load_plan() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def validate_pack() -> None:
    seen: set[str] = set()
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_14:
        assert SLUG_RE.match(slug), "неверный slug: %s" % slug
        assert slug not in seen, "дубль slug в паке: %s" % slug
        seen.add(slug)
        assert rubric in RUBRICS, "неизвестная рубрика: %s" % rubric
        assert tag in TAGS, "неизвестная метка: %s" % tag
        assert 1 <= len(title) <= 100, "заголовок %d знаков: %s" % (len(title), slug)
        assert angle.strip(), "пустой angle: %s" % slug


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    validate_pack()
    pack = {}
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_14:
        pack[slug] = {"slug": slug, "title": title, "rubric": rubric,
                      "angle": angle, "status": "new", "tag": tag}

    plan = load_plan()
    before = [t["slug"] for t in plan["topics"]]
    written = {p.stem for p in CONTENT.rglob("*.md")}
    pending = [slug for slug in pack if slug not in set(before) and slug not in written]
    skipped = len(pack) - len(pending)

    if not pending:
        print("добавлено тем: 0 | пропущено (уже были): %d | всего в банке: %d"
              % (skipped, len(before)))
        return

    # снапшот: если посторонний процесс перепишет файл, будет чем откатиться
    backup = PLAN.with_name(PLAN.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    backup.write_bytes(PLAN.read_bytes())

    # читаем заново прямо перед записью: в проекте параллельно работают другие сессии,
    # их правки (статусы, новые темы) не должны потеряться
    fresh = load_plan()
    have = {t["slug"] for t in fresh["topics"]}
    added = 0
    for slug in pending:
        if slug in have:
            continue
        fresh["topics"].append(pack[slug])
        have.add(slug)
        added += 1

    fresh["updated"] = datetime.now().isoformat(timespec="seconds")
    PLAN.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # проверка результата: файл валиден, старые темы целы, дублей slug нет
    check = load_plan()
    now_slugs = [t["slug"] for t in check["topics"]]
    lost = [slug for slug in before if slug not in set(now_slugs)]
    if lost:
        PLAN.write_bytes(backup.read_bytes())
        raise SystemExit("потеряны темы: %s — файл восстановлен из %s" % (lost, backup.name))
    if len(now_slugs) != len(set(now_slugs)):
        PLAN.write_bytes(backup.read_bytes())
        raise SystemExit("появились дубли slug — файл восстановлен из %s" % backup.name)
    backup.unlink(missing_ok=True)

    by_rubric: dict[str, int] = {}
    for t in check["topics"]:
        if t["status"] == "new":
            by_rubric[t["rubric"]] = by_rubric.get(t["rubric"], 0) + 1

    print("добавлено тем:", added, "| пропущено (уже были):", skipped, "| всего в банке:", len(check["topics"]))
    print("осталось new по рубрикам:", by_rubric)


if __name__ == "__main__":
    main()
