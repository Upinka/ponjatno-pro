#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Гарантирует, что Chrome запущен с портом отладки 9222.

Вызывается перед публикацией из планировщика.
Если порт закрыт — перезапускает Chrome с профилем пользователя
(сессия Дзена сохраняется) и ждёт готовности.
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PORT = 9222
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROFILE = str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data")

# DSH: пока запущена игра, Chrome не трогаем. Раньше каждый тик задачи
# (2 минуты — watchdog, 15 минут — публикация) при закрытом порте 9222 делал
# taskkill всего chrome.exe и поднимал видимое окно с --restore-last-session,
# а полноэкранная игра из-за этого сворачивалась.
GAME_PROCESSES = ("gta_sa.exe", "gta5.exe", "fivem.exe", "rdr2.exe")


def game_running() -> bool:
    try:
        out = subprocess.run(
            ["tasklist", "/NH", "/FO", "CSV"],
            capture_output=True, text=True, timeout=15,
        )
        text = (out.stdout or "").lower()
        return any(name in text for name in GAME_PROCESSES)
    except Exception:  # noqa: BLE001
        return False


def port_open(port: int = PORT) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def version() -> dict | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % PORT, timeout=3) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001
        return None


def kill_chrome() -> None:
    subprocess.run(["taskkill", "/IM", "chrome.exe", "/F"], capture_output=True, text=True)


def start_chrome() -> None:
    subprocess.Popen([CHROME, "--remote-debugging-port=%d" % PORT,
                      "--user-data-dir=%s" % PROFILE, "--restore-last-session"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if port_open() and version():
        print("Chrome: порт %d готов" % PORT)
        return 0

    if game_running():
        print("Chrome: запущена игра — не трогаю браузер, чтобы не сворачивать её")
        return 0

    print("Chrome: порт %d закрыт — перезапускаю с отладкой" % PORT)
    kill_chrome()
    for _ in range(10):
        if not port_open():
            break
        time.sleep(1)
    start_chrome()

    for _ in range(25):
        time.sleep(2)
        if port_open() and version():
            print("Chrome: поднят, порт %d готов" % PORT)
            return 0

    print("Chrome: не удалось поднять порт %d" % PORT)
    return 1


if __name__ == "__main__":
    sys.exit(main())
