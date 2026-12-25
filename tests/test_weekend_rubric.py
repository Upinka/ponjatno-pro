#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты выходного новогоднего расписания 26–27.12.2026."""

from __future__ import annotations

import datetime as dt
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import next_topic as nt  # noqa: E402


class WeekendWeightsTests(unittest.TestCase):
    def test_saturday_morning_is_six_themes_with_five_new_year_articles(self) -> None:
        d = dt.date(2026, 12, 26)
        weights = nt.weights_for_slot("morning", d)
        self.assertEqual(len(weights), 6)
        self.assertEqual(weights[0], "rabota-i-dohod")  # заметка
        self.assertEqual(weights[1:], ["novyj-god"] * 5)  # 3 статьи + 2 доп.
        picks = [nt.rubric_for_slot("morning", d, offset=i) for i in range(6)]
        self.assertEqual(picks, weights)

    def test_midday_and_evening_give_four_new_year_articles(self) -> None:
        d = dt.date(2026, 12, 27)
        self.assertEqual(
            [nt.rubric_for_slot("midday", d, offset=i) for i in range(4)],
            ["rabota-i-dohod", "novyj-god", "novyj-god", "karta-i-put"],
        )
        self.assertEqual(
            [nt.rubric_for_slot("evening", d, offset=i) for i in range(4)],
            ["novyj-god", "igry", "novyj-god", "muzyka"],
        )

    def test_weekend_boost_is_limited_to_configured_dates(self) -> None:
        self.assertTrue(nt.is_weekend_boost(dt.date(2026, 12, 26)))
        self.assertTrue(nt.is_weekend_boost(dt.date(2026, 12, 27)))
        self.assertFalse(nt.is_weekend_boost(dt.date(2026, 12, 25)))
        self.assertFalse(nt.is_weekend_boost(dt.date(2026, 12, 28)))
        self.assertFalse(nt.is_weekend_boost(dt.date(2027, 1, 2)))
        self.assertEqual(nt.weights_for_slot("morning", dt.date(2026, 12, 25))[0], "dom-i-byt")
        self.assertEqual(nt.weights_for_slot("morning", dt.date(2027, 1, 2))[0], "dom-i-byt")

    def test_all_weekend_rubrics_are_known(self) -> None:
        for date_s in nt.WEEKEND_BOOST["dates"]:
            d = dt.date.fromisoformat(date_s)
            for slot in ("morning", "midday", "evening"):
                for rubric in nt.weights_for_slot(slot, d):
                    self.assertIn(rubric, nt.RUBRICS, (date_s, slot, rubric))

    def test_extra_morning_articles_match_weights(self) -> None:
        boost = nt.WEEKEND_BOOST
        self.assertEqual(boost["extra_morning_articles"], 2)
        self.assertEqual(len(nt.weights_for_slot("morning", dt.date(2026, 12, 26))),
                         4 + boost["extra_morning_articles"])

    @unittest.skipUnless(dt.date.today() < dt.date(2026, 12, 26),
                         "запас тем проверяется до начала выходных")
    def test_enough_fresh_new_year_topics_for_the_weekend(self) -> None:
        plan = json.loads((ROOT / "content-plan.json").read_text(encoding="utf-8"))
        new_ny = [t for t in plan["topics"]
                  if t.get("status") == "new" and t.get("rubric") == "novyj-god"]
        self.assertGreaterEqual(len(new_ny), 18)
        self.assertEqual(len({t["slug"] for t in new_ny}), len(new_ny))
        for t in new_ny:
            self.assertTrue(t.get("title") and t.get("angle"), t.get("slug"))
        rejected = [t for t in plan["topics"] if t.get("slug") == "girlyanda-bez-pozhara"]
        self.assertTrue(rejected and rejected[0].get("status") == "rejected")


if __name__ == "__main__":
    unittest.main()
