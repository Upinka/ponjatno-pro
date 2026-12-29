#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Единый список официальных источников для ОТК (check_template + quality_check).

Список один на весь проект: правьте здесь, а не в двух файлах.

Уровни:
  * государственные органы и ведомства РФ (gov.ru и профильные домены);
  * официальные правовые базы и государственные издания;
  * официальные платформы/производители (игры, техника) — первоисточники;
  * международные организации — для тем про здоровье, статистику, рынок труда.
"""
from __future__ import annotations

STATE = (
    # Кремль, правительство, парламент, право
    "gov.ru", "kremlin.ru", "government.ru", "pravo.gov.ru", "publication.pravo.gov.ru",
    "duma.gov.ru", "gosduma.gov.ru", "council.gov.ru", "fssp.gov.ru", "mvd.ru", "мвд.рф",
    # Финансы, налоги, труд, соцстрах
    "cbr.ru", "nalog.gov.ru", "nalog.ru", "minfin.gov.ru", "economy.gov.ru",
    "mintrud.gov.ru", "rostrud.gov.ru", "sfr.gov.ru", "pfr.gov.ru", "foms.gov.ru",
    "rosstat.gov.ru",
    # Отраслевые ведомства
    "minpromtorg.gov.ru", "minstroyrf.gov.ru", "mchs.gov.ru", "rospotrebnadzor.ru",
    "rospn.gov.ru", "rkn.gov.ru", "gosuslugi.ru", "gibdd.ru", "гибдд.рф",
    "minzdrav.gov.ru", "minobrnauki.gov.ru", "edu.gov.ru", "culture.gov.ru",
    "mintrans.gov.ru", "minenergo.gov.ru", "digital.gov.ru", "fas.gov.ru",
    "rosreestr.gov.ru", "customs.gov.ru", "rosavtodor.gov.ru", "rosguard.gov.ru",
    "mil.ru", "mid.ru", "rospatent.gov.ru", "roskachestvo.gov.ru",
    "rostransnadzor.gov.ru", "roszdravnadzor.gov.ru", "minjust.gov.ru",
    # Региональные органы власти — крупнейшие регионы (домены проверены: существуют и отвечают)
    "mos.ru", "mosreg.ru", "gov.spb.ru",
    # punycode-версии: гибдд.рф, мвд.рф
    "xn--90adear.xn--p1ai", "xn--b1aew.xn--p1ai",
    # Татарстан, Башкортостан, Удмуртия, Чувашия, Марий Эл, Коми, Карелия
    "tatarstan.ru", "bashkortostan.ru", "udmurt.ru", "cap.ru", "mari-el.gov.ru",
    "rkomi.ru", "gov.karelia.ru",
    # Свердловская, Нижегородская, Самарская, Ростовская, Челябинская, Новосибирская,
    # Омская, Томская, Кемеровская, Иркутская, Тюменская, Оренбургская, Волгоградская,
    # Саратовская, Ульяновская, Тульская, Ярославская, Ленинградская, Калининградская,
    # Мурманская, Архангельская, Вологодская, Амурская, Сахалинская
    "midural.ru", "government.nnov.ru", "samregion.ru", "donland.ru", "pravmin74.ru",
    "nso.ru", "omskportal.ru", "tomsk.gov.ru", "ako.ru", "irkobl.ru", "admtyumen.ru",
    "orenburg.ru", "volgograd.ru", "saratov.gov.ru", "ulgov.ru", "tularegion.ru",
    "yarregion.ru", "lenobl.ru", "gov39.ru", "gov-murman.ru", "dvinaland.ru",
    "vologda-oblast.ru", "amurobl.ru", "sakhalin.gov.ru",
    # Краснодарский, Красноярский, Пермский, Хабаровский, Приморский, Ставропольский,
    # Алтайский края; Крым, Севастополь; ХМАО, ЯНАО, Саха, Бурятия, Дагестан, Чечня, Камчатка
    "admkrai.krasnodar.ru", "krskstate.ru", "permkrai.ru", "khabkrai.ru", "primorsky.ru",
    "stavregion.ru", "altairegion22.ru", "crimea.gov.ru", "sev.gov.ru", "admhmao.ru",
    "yanao.ru", "sakha.gov.ru", "egov-buryatia.ru", "e-dag.ru", "chechnya.gov.ru",
    "kamgov.ru",
    # Белгородская, Воронежская, Брянская, Курская, Липецкая, Рязанская, Тамбовская,
    # Владимирская, Ивановская, Калужская, Костромская, Смоленская, Тверская, Мордовия
    "belregion.ru", "govvrn.ru", "bryanskobl.ru", "kursk.ru", "admlip.ru", "ryazan.gov.ru",
    "tambov.gov.ru", "avo.ru", "ivanovoobl.ru", "admoblkaluga.ru", "adm44.ru",
    "admin-smolensk.ru", "region.tver.ru", "e-mordovia.ru",
    # Официальные правовые базы и государственные издания
    "garant.ru", "consultant.ru", "rg.ru", "pnp.ru",
    # Государственные информагентства
    "tass.ru", "ria.ru", "interfax.ru",
)

PLATFORMS = (
    # Игровые платформы и издатели — первоисточники по играм
    "playstation.com", "xbox.com", "store.steampowered.com", "rockstargames.com",
    "nintendo.com", "epicgames.com", "ea.com", "ubisoft.com", "cdprojektred.com",
    "store.epicgames.com", "news.xbox.com",
    # Российские ИИ-платформы и их разработчики — первоисточники по моделям
    "giga.chat", "sber.ru", "cloud.ru",
    # Международные разработчики ИИ — первоисточники по моделям, ценам и API
    "alibabacloud.com", "qwencloud.com",
    # Справочные центры и документация OpenAI и Anthropic: тарифы, лимиты, справка
    "openai.com", "chatgpt.com", "claude.com", "anthropic.com",
    # Производители техники — первоисточники по характеристикам
    "nvidia.com", "amd.com", "intel.com", "microsoft.com", "apple.com", "samsung.com",
)

INTERNATIONAL = (
    "who.int", "un.org", "worldbank.org", "imf.org", "oecd.org", "ilo.org",
    "wto.org", "ec.europa.eu", "europa.eu",
)

OFFICIAL = tuple(dict.fromkeys(STATE + PLATFORMS + INTERNATIONAL))


def is_official(url: str) -> bool:
    low = url.lower()
    return any(d in low for d in OFFICIAL)


if __name__ == "__main__":
    print("официальных доменов:", len(OFFICIAL))
