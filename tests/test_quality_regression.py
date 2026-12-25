#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Регрессия: корректные годы, даты, модели и ГОСТы не должны снижать оценку."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
import quality_check as qc  # noqa: E402


class UnitlessNumbersRegression(unittest.TestCase):
    def test_years_dates_urls_and_models_do_not_cost_points(self) -> None:
        articles = {a.slug: a for a in build.load_articles()}
        base = articles.get("pensionnye-nakopleniya-pds-2027")
        if base is None:
            self.skipTest("нет статьи-фикстуры pensionnye-nakopleniya-pds-2027")
        self.assertEqual(qc.check(base)[0], 100)

        # Именно на таких строках старый regex «числа без единиц» штрафовал
        # чистые статьи на 2 балла и превращал 100 в 98.
        extra = (
            "\n\n## Проверка формата чисел\n\n"
            "В 2027 году выплаты пересчитают 22.12.2026. По ГОСТ 16371-2014 "
            "и закону № 2300-1 это 3 000–5 000 ₽, а модели RTX 5080 и "
            "Ryzen 5 5600 стоят иначе — 150–300 минут. Ссылка: "
            "https://example.com/2026/12/29733295.shtml, телефон "
            "8 800 100 00 01, температура 180 °C.\n"
        )
        article = copy.copy(base)
        article.body_md = base.body_md + extra
        score, issues = qc.check(article)
        self.assertFalse(
            any("числа без единиц" in msg for _, msg in issues),
            issues,
        )
        self.assertEqual(score, 100, issues)


if __name__ == "__main__":
    unittest.main()
