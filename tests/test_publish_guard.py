#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты чистых функций публикатора: дубли, источники цифр, слоты, капча.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import dzen_publish_api as pub  # noqa: E402
import publish_to_channel as channel  # noqa: E402


class ChannelTextTests(unittest.TestCase):
    def test_plain_text_drops_markdown_code_backticks(self) -> None:
        html = "<p>В документации `qwen4-max` указан контекст 1 млн токенов.</p>"
        self.assertEqual(channel.plain(html),
                         "В документации qwen4-max указан контекст 1 млн токенов.")
        self.assertNotIn("`", channel.plain(html))


class TitleTests(unittest.TestCase):
    def test_norm_title(self) -> None:
        self.assertEqual(pub.norm_title("GTA 6: «Что успеть» — и на что не тратить?"),
                         "gta 6 что успеть и на что не тратить")
        self.assertEqual(pub.norm_title("Ёлка   и   ёж"), "елка и еж")

    def test_same_title_is_duplicate(self) -> None:
        self.assertTrue(pub.similar_titles("Замена смесителя своими руками",
                                           "Замена смесителя своими руками!"))

    def test_title_with_suffix_is_duplicate(self) -> None:
        self.assertTrue(pub.similar_titles(
            "Как играть в GTA 6 без спойлеров",
            "Как играть в GTA 6 без спойлеров: 6 правил"))

    def test_different_titles_are_not_duplicates(self) -> None:
        self.assertFalse(pub.similar_titles(
            "GTA 6: что успеть в первые дни",
            "ОСАГО и КАСКО: как не купить лишнего"))

    def test_find_duplicate_returns_published_item(self) -> None:
        live = [{"title": "Порядок в документах за выходные", "url": "https://dzen.ru/a/x"}]
        hit = pub.find_duplicate("Порядок в документах за выходные", live)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["url"], "https://dzen.ru/a/x")


class SourceTests(unittest.TestCase):
    def test_risky_numbers(self) -> None:
        found = pub.risky_numbers("Выросло на 15% и до 3,79 млрд долларов")
        self.assertTrue(any("15%" in f for f in found))
        self.assertTrue(any("3,79" in f for f in found))
        self.assertEqual(pub.risky_numbers("Просто текст без цифр"), [])

    def test_source_mentions(self) -> None:
        self.assertEqual(pub.source_mentions("По данным lenta.ru и vc.ru"),
                         ["lenta.ru", "vc.ru"])
        self.assertEqual(pub.source_mentions("https://example.com/a"), ["https://example.com/a"])

    def test_numbers_without_source_detected(self) -> None:
        text = "Замена стоит 2 000 и занимает 50% времени"
        self.assertTrue(pub.risky_numbers(text))
        self.assertEqual(pub.source_mentions(text), [])

    def test_numbers_with_source_are_ok(self) -> None:
        text = "По данным lenta.ru, расход вырос на 15%"
        self.assertTrue(pub.source_mentions(text))

    def test_foreign_marker(self) -> None:
        row = {"pubid": "x", "title": "Т", "chars": 1000, "cover": "",
               "priority": 1}
        drafts = {"x": {"text": "Цена 118 178 ₸ за игру", "cover_id": "img"}}
        problems = pub.check_item(row, [], drafts)
        self.assertTrue(any("чужой регион" in p for p in problems), problems)


class CheckTests(unittest.TestCase):
    def test_short_text_is_blocked(self) -> None:
        row = {"pubid": "x", "title": "Т", "chars": 120, "priority": 1}
        drafts = {"x": {"text": "коротко", "cover_id": "img"}}
        problems = pub.check_item(row, [], drafts)
        self.assertTrue(any("короче" in p for p in problems), problems)

    def test_ready_item_has_no_problems(self) -> None:
        text = ("Замена смесителя занимает час. Проверьте давление по m24.ru "
                "и купите прокладку за 50 рублей.") * 20
        row = {"pubid": "x", "title": "Замена смесителя", "chars": len(text),
               "cover": "dom-smesitel.jpg", "priority": 1}
        drafts = {"x": {"text": text, "cover_id": "img"}}
        self.assertEqual(pub.check_item(row, [], drafts), [])

    def test_missing_cover_is_blocked(self) -> None:
        text = "Текст без чисел. " * 40
        row = {"pubid": "nope", "title": "Т", "chars": len(text), "cover": "no-such-file.jpg"}
        drafts = {"nope": {"text": text, "cover_id": None}}
        problems = pub.check_item(row, [], drafts)
        self.assertTrue(any("обложк" in p for p in problems), problems)


class CaptchaTests(unittest.TestCase):
    CAPTCHA_BODY = ('{"errors":[{"type":"captcha-required-error","message":""}],'
                    '"captchaLink":"https://id.vk.ru/not_robot_captcha?domain=dzen.ru"}')

    def test_captcha_api_response_detected(self) -> None:
        self.assertTrue(pub.is_captcha_api_response(
            {"status": 200, "body": self.CAPTCHA_BODY}))
        self.assertTrue(pub.is_captcha_api_response(
            {"status": 400, "body": '{"errors":[{"type":"captcha-required-error"}]}'}))

    def test_success_response_is_not_captcha(self) -> None:
        self.assertFalse(pub.is_captcha_api_response({"status": 200, "body": '{"ok":true}'}))
        self.assertFalse(pub.is_captcha_api_response(None))
        self.assertFalse(pub.is_captcha_api_response(
            {"status": 500, "body": '{"error":"internal"}'}))

    def test_captcha_link_extracted(self) -> None:
        link = pub.captcha_link_from_response({"status": 200, "body": self.CAPTCHA_BODY})
        self.assertTrue(link.startswith("https://id.vk.ru/not_robot_captcha"))

    def test_waiting_state_is_not_clear(self) -> None:
        state = {"state": "waiting_confirmation"}
        self.assertNotEqual(state.get("state"), pub.CLEAR)

    def test_captcha_message_has_required_content(self) -> None:
        text = pub.captcha_message(
            {"title": "Замена смесителя", "pubid": "6b0"},
            ["ответ API: captcha-required-error", "iframe SmartCaptcha"])
        for fragment in ("Требуется подтверждение капчи", "328 608 845",
                         "Ponjatno2026", "RustDesk", "resume", "ждёт подтверждения"):
            self.assertIn(fragment, text)

    def test_captcha_message_escapes_title(self) -> None:
        text = pub.captcha_message({"title": "<b>взлом</b> & co", "pubid": "x"}, [])
        self.assertNotIn("<b>взлом</b>", text)
        self.assertIn("&lt;b&gt;", text)


class RustDeskTests(unittest.TestCase):
    def test_missing_service_is_not_ok(self) -> None:
        info = pub.check_rustdesk("NoSuchServiceDSHTest")
        if not info.get("service"):
            self.skipTest("PowerShell недоступен: %s" % info.get("error"))
        self.assertFalse(info["service_running"])
        self.assertFalse(info["ok"])

    def test_summary_reports_problem(self) -> None:
        text = pub.rustdesk_summary({"ok": False, "service": "Stopped", "processes": 0})
        self.assertIn("ПРОБЛЕМА", text)
        self.assertIn("Stopped", text)


class SlotTests(unittest.TestCase):
    def at(self, hour: int, minute: int = 0) -> dt.datetime:
        return dt.datetime(2026, 11, 29, hour, minute, tzinfo=pub.MSK)

    def test_current_slot_inside_window(self) -> None:
        when = pub.slot_for_now(self.at(13, 52))
        self.assertIsNotNone(when)
        self.assertEqual(pub.slot_key(when), "2026-11-29 13:00")

    def test_no_slot_before_first(self) -> None:
        self.assertIsNone(pub.slot_for_now(self.at(8, 30)))

    def test_window_is_two_hours(self) -> None:
        self.assertIsNone(pub.slot_for_now(self.at(15, 5)))
        self.assertIsNotNone(pub.slot_for_now(self.at(14, 59)))

    def test_next_slots_order(self) -> None:
        slots = pub.next_slot_times(self.at(13, 52), 5)
        self.assertEqual([pub.slot_key(s) for s in slots], [
            "2026-11-29 18:00", "2026-11-29 22:00",
            "2026-11-30 09:00", "2026-11-30 13:00", "2026-11-30 18:00"])

    def test_slot_labels(self) -> None:
        self.assertEqual(pub.slot_label(self.at(9, 0)), "29.11 09:00 МСК")


class PublishedMergeTests(unittest.TestCase):
    def test_merge_keeps_other_fields(self) -> None:
        data = {"other": {"title": "чужое"}, "6b0": {"keep": 1}}
        out = pub.merge_published(data, {"pubid": "6b0", "url": "u", "title": "t"})
        self.assertEqual(out["other"], {"title": "чужое"})
        self.assertEqual(out["6b0"]["keep"], 1)
        self.assertEqual(out["6b0"]["url"], "u")

    def test_merge_into_empty(self) -> None:
        out = pub.merge_published({}, {"pubid": "x", "url": "u"})
        self.assertEqual(out["x"]["url"], "u")

    def test_merge_into_list(self) -> None:
        out = pub.merge_published([{"pubid": "a", "url": "old"}],
                                  {"pubid": "a", "url": "new"})
        self.assertEqual(out[0]["url"], "new")
        self.assertEqual(len(out), 1)


class SelectionTests(unittest.TestCase):
    """Регрессия бага выбора: удалённый материал «Замена смесителя».

    До починки build_ready/pick_next отсекали только status="published",
    поэтому строка со status="deleted" снова и снова уходила в публикацию:
    GET публикации отдавал 404, слот падал в "error", цикл повторялся.
    """

    TEXT = ("Материал готов к публикации, текст длинный и без цифр, "
            "без ссылок на чужие регионы и без валют. ") * 10   # > 400 знаков
    DELETED = "6b095eee34e0bf79e48e4897"

    def row(self, pubid: str, status: str = "", priority: int = 1) -> dict:
        return {"pubid": pubid, "title": "Материал " + pubid,
                "chars": len(self.TEXT), "priority": priority,
                "status": status, "cover": ""}

    def drafts(self, *pubids: str) -> dict:
        return {p: {"text": self.TEXT, "cover_id": "img"} for p in pubids}

    def state(self, rows: list[dict], published=None, rework=None, deleted=None,
              retry_rework: bool = False) -> dict:
        return pub.build_ready(rows, [], self.drafts(*[r["pubid"] for r in rows]),
                               published=published if published is not None else {},
                               rework=rework if rework is not None else set(),
                               deleted=deleted if deleted is not None else {},
                               retry_rework=retry_rework)

    def test_deleted_status_is_not_ready(self) -> None:
        state = self.state([self.row("del-1", "deleted")])
        self.assertEqual(state["ready"], [])
        self.assertEqual(len(state["skipped"]), 1)
        self.assertEqual(state["skipped"][0][1], pub.R_STATUS + "deleted")
        self.assertEqual(state["blocked"], [])

    def test_skip_status_is_not_ready(self) -> None:
        for status in ("skip", "skipped", "removed", "archived", "banned"):
            state = self.state([self.row("x-" + status, status)])
            self.assertEqual(state["ready"], [], status)
            self.assertEqual(len(state["skipped"]), 1, status)

    def test_waiting_captcha_status_is_not_ready(self) -> None:
        for status in ("waiting_captcha", "waiting_confirmation", "scheduled"):
            state = self.state([self.row("cap-" + status, status)])
            self.assertEqual(state["ready"], [], status)

    def test_published_row_goes_to_done(self) -> None:
        state = self.state([self.row("pub-1", "published")])
        self.assertEqual(state["ready"], [])
        self.assertEqual(len(state["done"]), 1)
        self.assertEqual(state["skipped"], [])

    def test_published_registry_row_goes_to_done(self) -> None:
        state = self.state([self.row("in-registry")],
                           published={"in-registry": {"url": "u"}})
        self.assertEqual(state["ready"], [])
        self.assertEqual(len(state["done"]), 1)

    def test_deleted_marker_without_status_is_not_ready(self) -> None:
        """pubid в published.json -> _deleted исключается даже без status."""
        state = self.state([self.row("gone-1")], deleted={"gone-1": {}})
        self.assertEqual(state["ready"], [])
        self.assertEqual(state["skipped"][0][1], pub.R_DELETED)

    def test_rework_row_is_skipped_not_blocked(self) -> None:
        state = self.state([self.row("rw-1")], rework={"rw-1"})
        self.assertEqual(state["ready"], [])
        self.assertEqual(state["blocked"], [])
        self.assertEqual(state["skipped"][0][1], pub.R_REWORK)
        retry = self.state([self.row("rw-1")], rework={"rw-1"}, retry_rework=True)
        self.assertEqual(len(retry["ready"]), 1)

    def test_healthy_row_stays_ready(self) -> None:
        state = self.state([self.row("good-1")])
        self.assertEqual([r["pubid"] for r in state["ready"]], ["good-1"])

    def test_content_problem_goes_to_blocked(self) -> None:
        rows = [{"pubid": "short-1", "title": "Короткий", "chars": 100,
                 "priority": 1, "status": "", "cover": ""}]
        state = pub.build_ready(rows, [], {"short-1": {"text": "мало", "cover_id": "img"}},
                                published={}, rework=set(), deleted={})
        self.assertEqual(state["ready"], [])
        self.assertEqual(len(state["blocked"]), 1)

    def test_check_item_blocks_deleted_and_captcha(self) -> None:
        """Страховка для прямых команд one/schedule/resume."""
        for status in ("deleted", "skip", "waiting_captcha"):
            problems = pub.check_item(self.row("direct-" + status, status), [],
                                      self.drafts("direct-" + status),
                                      published={}, deleted={})
            self.assertTrue(any("не публикуется" in p for p in problems), (status, problems))
        problems = pub.check_item(self.row("direct-gone"), [],
                                  self.drafts("direct-gone"),
                                  published={}, deleted={"direct-gone": {}})
        self.assertTrue(any("удалён из Дзена" in p for p in problems), problems)

    def test_pick_next_ignores_deleted_row(self) -> None:
        """Прямая проверка функции, которую зовёт publish --slot now."""
        rows = [self.row("aaa-deleted", "deleted"), self.row("zzz-ok")]
        skipped: list = []
        with mock.patch.object(pub, "load_queue", return_value=rows), \
                mock.patch.object(pub, "fetch_live_published", return_value=[]), \
                mock.patch.object(pub, "load_drafts",
                                  return_value=self.drafts("aaa-deleted", "zzz-ok")), \
                mock.patch.object(pub, "load_published", return_value={}), \
                mock.patch.object(pub, "published_deleted", return_value={}), \
                mock.patch.object(pub, "rework_ids", return_value=set()):
            row, fresh = pub.pick_next(None, skipped=skipped)
        self.assertIsNotNone(row)
        self.assertEqual(row["pubid"], "zzz-ok")
        self.assertEqual(fresh, [])
        self.assertEqual(skipped[0][0]["pubid"], "aaa-deleted")

    def test_pick_next_returns_nothing_when_only_dead_rows(self) -> None:
        rows = [self.row("only-deleted", "deleted"), self.row("only-skip", "skip")]
        with mock.patch.object(pub, "load_queue", return_value=rows), \
                mock.patch.object(pub, "fetch_live_published", return_value=[]), \
                mock.patch.object(pub, "load_drafts",
                                  return_value=self.drafts("only-deleted", "only-skip")), \
                mock.patch.object(pub, "load_published", return_value={}), \
                mock.patch.object(pub, "published_deleted", return_value={}), \
                mock.patch.object(pub, "rework_ids", return_value=set()):
            row, fresh = pub.pick_next(None)
        self.assertIsNone(row)
        self.assertEqual(fresh, [])

    def test_real_queue_excludes_dead_rows(self) -> None:
        """Живая очередь: ни одна удалённая/пропущенная строка не готова."""
        rows = pub.load_queue()
        state = pub.build_ready(rows, [], pub.load_drafts())
        ids = {str(r.get("pubid")) for r in state["ready"]}
        dead = {str(r.get("pubid")) for r in rows
                if pub.row_status(r) in pub.DEAD_STATUSES}
        self.assertFalse(ids & dead, "мёртвые материалы попали в очередь: %s" % (ids & dead))
        self.assertNotIn(self.DELETED, ids,
                         "удалённая «Замена смесителя» снова в очереди публикации")

    def test_published_service_keys_are_ignored(self) -> None:
        """published.json._deleted — не публикация: в реестр не попадает."""
        self.assertNotIn(self.DELETED, pub.load_published())
        self.assertIn(self.DELETED, pub.published_deleted())


class ReasonTextTests(unittest.TestCase):
    def test_reasons_are_readable(self) -> None:
        self.assertIn("уже опубликован", pub.reason_text(pub.R_PUBLISHED))
        self.assertIn("удалён из Дзена", pub.reason_text(pub.R_DELETED))
        self.assertIn("доработке", pub.reason_text(pub.R_REWORK))
        self.assertIn("deleted", pub.reason_text(pub.R_STATUS + "deleted"))


if __name__ == "__main__":
    unittest.main()
