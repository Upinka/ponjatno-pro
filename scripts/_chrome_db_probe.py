#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Копирует БД Chrome вместе с -wal и показывает cookie Дзена/Яндекса."""
from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

PROFILE = Path(r"C:\Users\Сашка\AppData\Local\Google\Chrome\User Data\Default")
WORK = Path(r"F:\ProjectDeepSeek\dzen-portal\logs\_chrome_dbs")


def copy_db(src: Path) -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    dst = WORK / src.name
    shutil.copy2(src, dst)
    for suffix in ("-wal", "-shm"):
        side = src.with_name(src.name + suffix)
        if side.exists():
            shutil.copy2(side, dst.with_name(dst.name + suffix))
    return dst


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    cookies = copy_db(PROFILE / "Network" / "Cookies")
    con = sqlite3.connect(str(cookies))
    rows = con.execute(
        "select host_key, name, length(value), length(encrypted_value), "
        "substr(encrypted_value, 1, 3), expires_utc from cookies "
        "where host_key like '%dzen%' or host_key like '%yandex%' "
        "order by host_key, name").fetchall()
    for host, name, vlen, elen, pre, exp in rows:
        print("%-24s %-26s v=%-4d enc=%-4d pre=%r" % (host, name, vlen, elen, pre))
    print("cookies total:", len(rows))

    logins = copy_db(PROFILE / "Login Data")
    con2 = sqlite3.connect(str(logins))
    tables = [r[0] for r in con2.execute("select name from sqlite_master where type='table'")]
    print("login db tables:", tables)
    if "logins" in tables:
        for url, user, elen in con2.execute(
                "select origin_url, username_value, length(encrypted_value) from logins"):
            print("  %s | user=%r | enc=%d" % (url, user, elen))


if __name__ == "__main__":
    main()
