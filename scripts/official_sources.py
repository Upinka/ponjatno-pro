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
    # Региональные органы власти
    "mos.ru", "mosreg.ru", "gov.spb.ru",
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
