#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Недельное пополнение банка тем по новостному фону.

    python scripts/add_trend_topics.py

Пак тем собран по новостям конца ноября — начала декабря 2026 года:
МРОТ-2027, НДС 22% на зарубежные покупки, крипторынок Мосбиржи,
GigaChat MAX и школьная нейросеть, пауза в обучении моделей,
индексация ЖКХ, утильсбор-2027, льготный автокредит, зимние шины.

Скрипт идемпотентный: существующие slug пропускаются, старые темы не меняются.
Метки: trend (актуально сейчас), season (сезонное).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "content-plan.json"

# (slug, title, rubric, angle, tag)
TREND_PACK_2026_12_05 = [
    # работа и доход
    ("mrot-2027-28935", "МРОТ 28 935 ₽ с 2027 года: кого касается и как проверить зарплату", "rabota-i-dohod",
     "кому обязаны поднять оклад, как считать взносы малого бизнеса", "trend"),
    ("kriptobirzha-limity-2027", "Криптобиржа для новичка: лимит 300 000 ₽ и налог на доход", "rabota-i-dohod",
     "тестирование, годовой лимит, что придётся задекларировать", "trend"),
    ("nds-dlya-sellerov-2027", "НДС 22% и селлеры: как пересчитать цены на маркетплейсе", "rabota-i-dohod",
     "маржа, когда налог входит в цену, что успеть до января", "trend"),

    # ИИ и инструменты
    ("gigachat-max-novye-modeli", "GigaChat MAX: что умеет новая модель и кому хватит бесплатной", "ii-instrumenty",
     "экспертные ответы, многошаговый диалог, цена подписки", "trend"),
    ("nejroset-dlya-shkol-2027", "Нейросеть для школ: что она будет уметь и кто её делает", "ii-instrumenty",
     "какие задачи отдадут машине и что останется учителю", "trend"),
    ("ii-pauza-bezopasnost", "ИИ-гиганты притормозили обучение моделей: что это значит для нас", "ii-instrumenty",
     "пауза на 14 дней, риски самообучения, доступность сервисов", "trend"),

    # дом и быт
    ("nds-na-posylki-2027", "НДС 22% на зарубежные посылки: что подорожает с 2027 года", "dom-i-byt",
     "какие покупки попадут под налог и что успеть до Нового года", "trend"),
    ("indeksaciya-zhkh-2027", "ЖКХ с 1 июля 2027: индексация 8,6% и региональные надбавки", "dom-i-byt",
     "как посчитать свою квитанцию и где смотреть местную цифру", "trend"),
    ("subsidiya-zhkh-2027", "Субсидия на ЖКХ: как посчитать право и оформить без ошибок", "dom-i-byt",
     "порог по доле расходов, документы, причины отказа", "trend"),

    # авто и путь
    ("utilsbor-2027-cena-avto", "Утильсбор с 2027: почему машина подорожает на 234 тысячи", "karta-i-put",
     "кого касается рост коэффициентов и когда выгоднее покупать", "trend"),
    ("lgotnyj-avtokredit-2027", "Льготный автокредит: скидка 20% и 25% на Дальнем Востоке", "karta-i-put",
     "какие категории и условия дают скидку и где подвох", "trend"),
    ("shtraf-za-letnyuyu-rezinu", "Летняя резина зимой: штраф 500 ₽ и глубина протектора 4 мм", "karta-i-put",
     "что проверяет инспектор и когда менять резину", "season"),
]


def load_plan() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    pack = {}
    for slug, title, rubric, angle, tag in TREND_PACK_2026_12_05:
        if len(title) > 100:
            raise SystemExit("слишком длинный заголовок (%d): %s" % (len(title), slug))
        pack[slug] = {"slug": slug, "title": title, "rubric": rubric,
                      "angle": angle, "status": "new", "tag": tag}

    plan = load_plan()
    before = [t["slug"] for t in plan["topics"]]
    pending = [slug for slug in pack if slug not in set(before)]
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

    # проверка результата: файл валиден и ни одна прежняя тема не исчезла
    check = load_plan()
    lost = [slug for slug in before if slug not in {t["slug"] for t in check["topics"]}]
    if lost:
        PLAN.write_bytes(backup.read_bytes())
        raise SystemExit("потеряны темы: %s — файл восстановлен из %s" % (lost, backup.name))
    backup.unlink(missing_ok=True)

    by_rubric: dict[str, int] = {}
    for t in check["topics"]:
        if t["status"] == "new":
            by_rubric[t["rubric"]] = by_rubric.get(t["rubric"], 0) + 1

    print("добавлено тем:", added, "| пропущено (уже были):", skipped, "| всего в банке:", len(check["topics"]))
    print("осталось new по рубрикам:", by_rubric)


if __name__ == "__main__":
    main()
