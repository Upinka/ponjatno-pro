#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Есть ли в Яндекс.Браузере живая сессия Дзена (только чтение копии БД)."""
from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

SRC = Path(r"C:\Users\Сашка\AppData\Local\Yandex\YandexBrowser\User Data\Profile 1\Network\Cookies")
WORK = Path(r"F:\ProjectDeepSeek\dzen-portal\logs\_yb")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    WORK.mkdir(parents=True, exist_ok=True)
    dst = WORK / "Cookies"
    shutil.copy2(SRC, dst)
    for suffix in ("-wal", "-shm"):
        side = SRC.with_name(SRC.name + suffix)
        if side.exists():
            try:
                shutil.copy2(side, dst.with_name(dst.name + suffix))
            except Exception as exc:  # noqa: BLE001
                print("side copy failed:", exc)
    con = sqlite3.connect("file:%s?mode=ro" % dst.as_posix(), uri=True)
    rows = con.execute(
        "select host_key, name, length(encrypted_value), substr(encrypted_value,1,3), "
        "length(value) from cookies where host_key like '%dzen%' or host_key like '%yandex%' "
        "order by host_key, name").fetchall()
    for host, name, elen, pre, vlen in rows:
        print("%-22s %-26s enc=%-5d pre=%-6r v=%d" % (host, name, elen, pre, vlen))
    print("total:", len(rows))


if __name__ == "__main__":
    main()
