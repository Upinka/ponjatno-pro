#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Недельное пополнение банка тем по новостному фону.

    python scripts/add_trend_topics.py

Пак тем собран по новостям первой недели декабря 2026 года:
спецрежим для платформенных занятых, двойная индексация пенсий и маткапитал-2027,
предустановка ИИ-помощников, ИИ-агент Apple, открытые модели Kimi K3.1,
маркировка товаров для дома и блокировка «Честного знака»,
компенсация капремонта с 70 лет, приёмка ремонта по акту жильцов,
новые правила техосмотра и отсрочка оплаты парковки.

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
TREND_PACK_2026_12_10 = [
    # работа и доход
    ("platformennyj-rezhim-2027", "Спецрежим для платформенных занятых: что готовят таксистам и курьерам", "rabota-i-dohod",
     "зачем обсуждают отдельный налог вместо НПД, сроки 2027 и что проверить самозанятому", "trend"),
    ("pensii-dvojnaya-indeksaciya-2027", "Пенсии в 2027: двойная индексация 6,8% и 3,3% — сколько добавится", "rabota-i-dohod",
     "как посчитать прибавку с февраля и апреля и кому повысят дважды", "trend"),
    ("matkapital-2027-million", "Маткапитал с февраля 2027: больше миллиона — на что хватит", "rabota-i-dohod",
     "новый размер, кто получает и на что хватит миллиона", "trend"),

    # ИИ и инструменты
    ("mincifry-ii-pomoshchniki-2027", "ИИ-помощник на смартфоне по умолчанию: что предустановят к 2027", "ii-instrumenty",
     "какие решения из реестра, что это значит при выборе телефона и суверенные модели с 2028", "trend"),
    ("apple-ii-agent-2027", "ИИ-агент Apple: что он сможет делать вместо вас к концу 2027", "ii-instrumenty",
     "переключение между приложениями, многошаговые задачи и чего ждать от Siri", "trend"),
    ("otkrytye-modeli-kimi-k3", "Kimi K3.1 Pro и открытые модели: зачем они, если есть ChatGPT", "ii-instrumenty",
     "открытые веса, локальный запуск и приватность против подписки", "trend"),

    # дом и быт
    ("markirovka-tovarov-doma-2027", "Маркировка товаров для дома с апреля 2027: что проверять", "dom-i-byt",
     "какие товары попадут в «Честный знак», как проверить код и что будет с ценами", "trend"),
    ("chestnyj-znak-blokirovka-2027", "«Честный знак» остановит продажи за три дня: как это защитит", "dom-i-byt",
     "дистанционная блокировка опасных партий с марта 2027 и что увидит покупатель", "trend"),
    ("kompensaciya-kapremont-70-let", "Компенсация за капремонт с 70 лет: кому вернут взнос", "dom-i-byt",
     "законопроект вместо порога 80 лет, условия и документы", "trend"),
    ("remont-mkd-akt-zhilcov", "Ремонт в доме примут только с подписью жильцов: что изменится", "dom-i-byt",
     "деньги УК после акта, как фиксировать недостатки и не подписывать формально", "trend"),

    # авто и путь
    ("tehosmotr-2027-novye-pravila", "Техосмотр с 1 марта 2027: новые правила для такси и старых авто", "karta-i-put",
     "сроки, периодичность и цифровая проверка диагностической карты", "trend"),
    ("parkovka-otsrochka-2027", "Оплата парковки с отсрочкой: кого избавят от штрафа", "karta-i-put",
     "что предлагают, когда платить и как оспорить, если не смог", "trend"),
]


def load_plan() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def validate_pack() -> None:
    seen: set[str] = set()
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_10:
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
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_10:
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
