#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Отправка отчёта в Telegram: текст из файла + опционально фото.

    python scripts/tg_send.py <текст-файл> [фото.png]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import tg_report  # noqa: E402


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    text_file = Path(sys.argv[1])
    photo = sys.argv[2] if len(sys.argv) > 2 else None
    text = text_file.read_text(encoding="utf-8").strip()
    env = tg_report.load_env()
    token, chat_id = env["TG_BOT_TOKEN"], env["TG_CHAT_ID"]
    if photo:
        try:
            tg_report.send_photo(photo, text, token, chat_id)
            return
        except SystemExit as exc:
            print("фото не ушло:", exc)
    tg_report.send(text, token, chat_id)


if __name__ == "__main__":
    main()
