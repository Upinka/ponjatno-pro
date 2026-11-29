#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Расширение банка тем до 90 позиций.

    python scripts/expand_bank.py

Добавляет темы с метками: trend (актуально сейчас), season (сезонное),
evergreen (уместно всегда). Приоритет при выборе: trend/season → evergreen.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "content-plan.json"

NEW_TOPICS = [
    # дом и быт
    ("kak-vybrat-odeyalo", "Как выбрать одеяло: вес, наполнитель и температура в спальне", "dom-i-byt", "без переплаты за «эко» и «антибактериальное»", "season"),
    ("zimnee-uteplenie-okon", "Утепление окон на зиму: что реально работает", "dom-i-byt", "ленты, плёнки и когда нужен мастер", "season"),
    ("plesen-v-vannoj", "Плесень в ванной: почему возвращается и как убрать навсегда", "dom-i-byt", "влажность, вентиляция, обработка", "evergreen"),
    ("kak-vybrat-plitku", "Как выбрать плитку для кухни: 6 параметров", "dom-i-byt", "износ, уход, цена за метр", "evergreen"),
    ("hranenie-ovoshhej-zimoj", "Хранение овощей зимой в квартире и на балконе", "dom-i-byt", "температура, влажность, ошибки", "season"),
    ("nakip-v-chajnike", "Накипь в чайнике: чем убрать и почему она возвращается", "dom-i-byt", "лимонная кислота, фильтры, жёсткость воды", "evergreen"),
    ("novogodnie-girlandy-bezopasnost", "Новогодние гирлянды: как не устроить пожар", "dom-i-byt", "мощность, блок питания, правила", "season"),
    ("remont-kraski-sten", "Покраска стен своими руками: что купить и как не испортить", "dom-i-byt", "грунт, валики, слои", "evergreen"),

    # работа и доход
    ("kak-prosit-povyshenie", "Как просить повышение: разговор, к которому готовятся заранее", "rabota-i-dohod", "аргументы, цифры, момент", "evergreen"),
    ("novogodnjaja-podrabotka", "Подработка в декабре: где реально платят перед праздниками", "rabota-i-dohod", "сферы, ставки, график", "season"),
    ("rezjume-2027", "Резюме в 2027: что убрать, что добавить", "rabota-i-dohod", "формат, ключевые слова, ИИ", "trend"),
    ("nalogovyj-vychet-za-obuchenie", "Налоговый вычет за обучение: как вернуть часть денег", "rabota-i-dohod", "кто может, документы, сроки", "season"),
    ("kak-najti-klientov-portfolio", "Как найти первых клиентов, если есть только портфолио", "rabota-i-dohod", "каналы, письма, тестовые задачи", "evergreen"),
    ("peregovory-o-zarplate", "Переговоры о зарплате: что говорить про вилку", "rabota-i-dohod", "формулировки, пауза, отказ", "evergreen"),
    ("podarki-kollegam-bjudzhet", "Подарки коллегам: как уложиться в бюджет и не попасть в неловкость", "rabota-i-dohod", "суммы, формат, этикет", "season"),
    ("udalennaja-vakansija-proverka", "Как проверить удалённую вакансию на обман", "rabota-i-dohod", "красные флаги, тестовые задания", "evergreen"),

    # ИИ и инструменты
    ("ii-dlja-planirovanija", "ИИ для планирования недели: что работает, а что нет", "ii-instrumenty", "сценарии, ограничения, шаблоны", "evergreen"),
    ("kak-proverit-tekst-ii", "Как понять, что текст написан нейросетью", "ii-instrumenty", "признаки, детекторы, пределы точности", "trend"),
    ("ii-dlja-jazykov", "ИИ для изучения языка: где помогает, а где мешает", "ii-instrumenty", "практика, ошибки, интервалы", "evergreen"),
    ("nejroset-dlja-biznesa-kartinki", "Генерация картинок для бизнеса: права и ограничения", "ii-instrumenty", "лицензии, товарные знаки, стиль", "trend"),
    ("bezopasnyj-zapros", "Безопасный запрос к модели: что не стоит отправлять", "ii-instrumenty", "данные, документы, рабочие тайны", "evergreen"),
    ("ii-perevody", "ИИ-переводы: когда хватит модели, а когда нужен человек", "ii-instrumenty", "контекст, термины, проверка", "evergreen"),
    ("servisy-dlja-vstrech", "Сервисы расшифровки встреч: что выбрать", "ii-instrumenty", "точность, приватность, цена", "trend"),
    ("ii-agenty-2027", "ИИ-агенты в 2027: что реально умеют", "ii-instrumenty", "агент vs чат, примеры, риски", "trend"),

    # авто и путь
    ("zimnjaja-doroga", "Зимняя дорога: 8 правил, которые спасают", "karta-i-put", "дистанция, торможение, шины", "season"),
    ("vybor-zimnej-reziny", "Как выбрать зимнюю резину: шипы или липучка", "karta-i-put", "климат, пробег, цена", "season"),
    ("dalnjaja-poezdka-zimoj", "Дальняя поездка зимой: что взять и как ехать", "karta-i-put", "трасса, ночёвка, аварийный набор", "season"),
    ("chto-delat-pri-dtp", "Что делать при ДТП: порядок действий по шагам", "karta-i-put", "европротокол, ГИБДД, страховая", "evergreen"),
    ("prodazha-avto-samostojatelno", "Продажа машины самостоятельно: как не потерять в цене", "karta-i-put", "фото, объявление, торг, безопасность", "evergreen"),
    ("proverka-avto-pered-pokupkoj", "Проверка машины перед покупкой: 10 пунктов", "karta-i-put", "кузов, документы, тест-драйв", "evergreen"),
    ("avtopravila-2027", "Что меняется для водителей в 2027 году", "karta-i-put", "штрафы, техосмотр, нововведения", "trend"),
    ("ehkonomija-topliva", "Экономия топлива: что работает, а что миф", "karta-i-put", "стиль езды, шины, обслуживание", "evergreen"),

    # игры
    ("gta-6-posle-prohozhdenija", "GTA 6 после финала: чем заняться в Леониде", "igry", "активности, коллекции, режимы", "trend"),
    ("igry-korotkie-sessii", "Игры на 20–30 минут: что выбрать для короткой сессии", "igry", "жанры, прогресс, цена", "evergreen"),
    ("mikrotransakcii", "Микротранзакции: как не потратить лишнего", "igry", "баттлпассы, лутбоксы, бюджет", "evergreen"),
    ("podarochnye-karty-steam", "Подарочные карты и распродажи: как экономить", "igry", "регионы, скидки, возврат", "season"),
    ("igry-dlja-detej", "Игры для детей: на что смотреть родителям", "igry", "возраст, онлайн, покупки", "evergreen"),
    ("vybor-konsoli-2027", "Какую консоль выбрать в 2027 году", "igry", "эксклюзивы, цена, подписка", "trend"),
    ("prohozhdenie-vdvoem", "Игры для двоих: как выбрать и не поссориться", "igry", "кооп, сложность, время", "evergreen"),

    # музыка
    ("novogodnie-plejlisty", "Новогодние плейлисты: как собрать, чтобы не надоело", "muzyka", "структура, длительность, повторы", "season"),
    ("muzyka-v-doroge", "Музыка в дороге: что работает в дальней поездке", "muzyka", "фон, усталость, безопасность", "evergreen"),
    ("muzyka-dlja-sna", "Музыка для сна: что помогает, а что мешает", "muzyka", "громкость, темп, привычка", "evergreen"),
    ("kak-vybrat-kolonku", "Как выбрать колонку для дома: 6 параметров", "muzyka", "комната, мощность, подключение", "evergreen"),
    ("muzykalnye-podpiski-2027", "Музыкальные подписки в 2027: что изменилось", "muzyka", "цены, каталоги, семейные планы", "trend"),
    ("zapis-domashnego-koncerta", "Как записать домашний концерт: минимум техники", "muzyka", "микрофон, свет, монтаж", "evergreen"),
]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    have = {t["slug"] for t in plan["topics"]}
    added = 0
    for slug, title, rubric, angle, tag in NEW_TOPICS:
        if slug in have:
            continue
        plan["topics"].append({
            "slug": slug, "title": title, "rubric": rubric,
            "angle": angle, "status": "new", "tag": tag,
        })
        added += 1

    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    by_tag: dict[str, int] = {}
    by_rubric: dict[str, int] = {}
    for t in plan["topics"]:
        if t["status"] != "new":
            continue
        by_tag[t.get("tag", "evergreen")] = by_tag.get(t.get("tag", "evergreen"), 0) + 1
        by_rubric[t["rubric"]] = by_rubric.get(t["rubric"], 0) + 1

    print("добавлено тем:", added, "| всего в банке:", len(plan["topics"]))
    print("новых по приоритету:", by_tag)
    print("новых по рубрикам:", by_rubric)


if __name__ == "__main__":
    main()
