#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Алерт владельцу о капче Дзена (текст + скриншот) в Telegram."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import tg_report  # noqa: E402


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    photo = str(ROOT / "shots" / "ui-publish-6b095eed2680b012bd2d1022.png")
    link = ""
    cap_file = ROOT / "dzen-manual" / "captcha.json"
    if cap_file.exists():
        link = json.loads(cap_file.read_text(encoding="utf-8")).get("captchaLink", "")

    text = (
        "⛔ <b>Дзен: публикация остановлена — капча</b>\n\n"
        "Что уже сделано:\n"
        "• найден рабочий способ публикации через editor API: "
        "<code>POST /editor-api/v2/update-publication-content-and-publish</code> (x-csrf-token + fp);\n"
        "• обложка и теги подставляются автоматически;\n"
        "• очередь из 30 черновиков разобрана по приоритетам, фактчек пройден.\n\n"
        "Блокер: при подтверждении публикации Дзен требует "
        "«Подтвердите, что вы не робот» (VK SmartCaptcha). "
        "По вашим правилам капчу не обхожу — остановился.\n\n"
        "👉 В открытом Chrome (экран «Публикация», черновик "
        "«GTA 6 вышла: 13 лет ожидания окончены») нажмите «Я не робот» — "
        "дальше продолжу сам.\n\n"
        + (("Ссылка на капчу (живёт несколько минут):\n" + link) if link else "")
    )
    env = tg_report.load_env()
    token, chat_id = env["TG_BOT_TOKEN"], env["TG_CHAT_ID"]
    try:
        tg_report.send_photo(photo, text, token, chat_id)
    except SystemExit as exc:
        print("фото не ушло:", exc)
        tg_report.send(text, token, chat_id)


if __name__ == "__main__":
    main()
