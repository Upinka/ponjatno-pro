#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Недельное пополнение банка тем по новостному фону.

    python scripts/add_trend_topics.py

Пак тем собран по новостному фону 15–21 декабря 2026 года: электронные квитанции
ЖКХ через Госуслуги с сентября 2027 года, привязка ИНН к банковским счетам, контроль
переводов физлиц, максимум пособия по уходу за ребёнком, новые проверки единого
пособия, рост штрафов за неоплату платных трасс, зимняя распродажа Steam и новости
«Ведьмака 4», Gemini Helium, маркировка ИИ-музыки и досрочные детские пособия.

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

RUBRICS = {
    "rabota-i-dohod", "ii-instrumenty", "dom-i-byt", "karta-i-put",
    "igry", "novyj-god", "novosti", "muzyka",
}
TAGS = {"trend", "season"}
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# (slug, title, rubric, angle, tag)
TREND_PACK_2026_12_21 = [
    # дом и быт: деньги в повседневных платежах
    ("kvitancii-zhkh-gosuslugi-2027", "Квитанции ЖКХ через Госуслуги с 1 сентября 2027: как получать", "dom-i-byt",
     "подтверждённая учётная запись, доставка через ГИС ЖКХ, отказ от электронной квитанции и бумажный вариант, что проверить в настройках", "trend"),
    ("inn-dlya-bankovskih-schetov-2027", "ИНН для банковской карты и вклада с 2027 года: что изменится", "dom-i-byt",
     "банк обязан установить ИНН при открытии счёта, действующих клиентов проверят до 1 января 2028 года, без ИНН с 1 июля 2028 года ограничат онлайн-доступ и снятие наличных", "trend"),

    # работа и доход
    ("perevody-fizlic-kontrol-fns-2027", "Переводы от физлиц под контролем с 2027: кому придётся объяснять доход", "rabota-i-dohod",
     "ориентир 2,4 млн ₽ в год, регулярные поступления от разных людей, что запросит ФНС и когда оформить самозанятость", "trend"),
    ("posobie-po-uhodu-2027-95581", "Пособие по уходу за ребёнком в 2027: максимум 95 580,88 ₽ в месяц", "rabota-i-dohod",
     "40% среднего заработка за 2025–2026 годы, прибавка 12 559,70 ₽ к максимуму 2026-го, кому платят и как оформить", "trend"),
    ("edinoe-posobie-10-mrot-proverki-2027", "Единое пособие в 2027: 10 МРОТ и проверка счетов — что предложил Минтруд", "rabota-i-dohod",
     "проект правил: минимум 10 МРОТ в год с января, обороты по счетам до 200% годового дохода семьи с апреля, какие доходы не учитывают", "trend"),

    # авто и путь
    ("shtraf-za-neoplatu-platnoy-trassy-2027", "Штраф за неоплату платной трассы вырастет до 10 000 ₽: кого коснётся", "karta-i-put",
     "для легковых 10 000 ₽ вместо 1 500 ₽, для грузовиков и автобусов 30 000 ₽, для «Платона» 20 000 ₽; вступление в силу через 10 дней после опубликования", "trend"),

    # игры
    ("zimnyaya-rasprodazha-steam-2027", "Зимняя распродажа Steam до 4 января: 5 проверок перед покупкой", "igry",
     "18 дней скидок до 21:00 МСК 4 января, история цен, правило возврата, во что играть и как не купить лишнее", "season"),
    ("vedmak-4-2028-chto-izvestno", "«Ведьмак 4»: 2 млн вишлистов и чего ждать от релиза в 2028 году", "igry",
     "открытый мир, охота по звукам и запахам, влияние Red Dead Redemption 2 и GTA 6; точная дата не объявлена", "trend"),

    # ИИ и инструменты
    ("gemini-helium-2026", "Gemini Helium: на 40% меньше токенов и от $1,50 за миллион", "ii-instrumenty",
     "быстрая модель Google для массовых задач: экономия выходных токенов, цены $1,50/$7,50 за миллион, контекст 1 млн и кому выгодно переключиться", "trend"),

    # музыка
    ("muzyka-ii-markirovka-2027", "ИИ-музыка с 1 марта 2027: маркировка на стримингах и чистка Tidal", "muzyka",
     "платформы от 500 тыс. пользователей в сутки, добровольная маркировка авторов, Tidal запретил полностью сгенерированные треки — что изменится для слушателя", "trend"),

    # Новый год: январские пособия приходят досрочно
    ("detskie-posobiya-dosrochno-dekabr-2026", "Детские пособия перед Новым годом: до 30 декабря на карту — кто получит", "novyj-god",
     "январские выплаты досрочно более 4 млн человек, единое пособие, уход за ребёнком и маткапитал до 3 лет, сроки на карты и через Почту России до 25 января", "season"),
]


def load_plan() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def validate_pack() -> None:
    seen: set[str] = set()
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_21:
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
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_21:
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
