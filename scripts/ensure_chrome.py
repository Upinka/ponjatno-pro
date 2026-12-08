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

# Chrome 136+ молча игнорирует --remote-debugging-port на СТАНДАРТНОЙ папке
# профиля (защита от кражи cookie), и порт 9222 не открывается. Обход —
# запускать тот же самый профиль через junction-ссылку с другим путём:
# cookie и вход в Дзен остаются на месте, а отладка открывается.
PROFILE_REAL = str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data")
PROFILE = str(Path.home() / "dzen-profile-link")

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


def ensure_profile_link() -> str:
    """Junction на настоящий профиль: другой путь, тот же вход в Дзен."""
    link = Path(PROFILE)
    if link.exists() and (link / "Default").exists():
        return str(link)
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        subprocess.run(["cmd", "/c", "rmdir", str(link)], capture_output=True, text=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), PROFILE_REAL],
                   capture_output=True, text=True)
    if not (link / "Default").exists():
        raise SystemExit("не удалось создать ссылку на профиль Chrome: %s" % link)
    return str(link)



def chrome_running() -> bool:
    """Есть ли уже запущенный Chrome (без нашего порта отладки)."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/FO", "CSV"],
                             capture_output=True, text=True, timeout=15).stdout
        return "chrome.exe" in out.lower()
    except Exception:  # noqa: BLE001
        return False


def start_chrome() -> None:
    profile = ensure_profile_link()
    subprocess.Popen([CHROME, "--remote-debugging-port=%d" % PORT,
                      "--user-data-dir=%s" % profile, "--restore-last-session",
                      "--no-first-run", "--no-default-browser-check",
                      "--disable-session-crashed-bubble", "--disable-infobars",
                      "--disable-features=ChromeWhatsNewUI,PrivacySandboxSettings4"],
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

    print("Chrome: порт %d закрыт" % PORT)
    if chrome_running():
        print("Chrome: уже запущен без отладки — не убиваю, чтобы не сбить сессии")
        return 1
    print("Chrome: не запущен — поднимаю с отладкой")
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
