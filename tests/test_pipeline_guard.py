#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тема не должна закрываться, если черновик не попал в очередь Дзена."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pipeline  # noqa: E402


class TopicDoneGuardTests(unittest.TestCase):
    def test_article_without_draft_stays_open(self) -> None:
        self.assertFalse(pipeline.can_mark_done("article", False, "", False, False))

    def test_article_with_pubid_but_not_queued_stays_open(self) -> None:
        self.assertFalse(pipeline.can_mark_done("article", False, "abc123", False, False))

    def test_article_in_rework_stays_open(self) -> None:
        self.assertFalse(pipeline.can_mark_done("article", False, "abc123", True, True))

    def test_article_created_and_queued_is_done(self) -> None:
        self.assertTrue(pipeline.can_mark_done("article", False, "abc123", True, False))

    def test_instruction_uses_same_guard(self) -> None:
        self.assertFalse(pipeline.can_mark_done("instruction", False, "", False, False))

    def test_note_does_not_go_to_dzen_and_is_done(self) -> None:
        self.assertTrue(pipeline.can_mark_done("note", False, "", False, False))

    def test_explicit_skip_publish_is_done(self) -> None:
        self.assertTrue(pipeline.can_mark_done("article", True, "", False, False))


if __name__ == "__main__":
    unittest.main()
