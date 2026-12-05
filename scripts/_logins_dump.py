#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сохранённые логины Chrome: что есть и каким ключом зашифровано."""
from __future__ import annotations

import sqlite3
import sys

DB = r"F:\ProjectDeepSeek\dzen-portal\logs\_chrome_dbs\Login Data"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    con = sqlite3.connect(DB)
    rows = con.execute(
        "select origin_url, username_value, length(password_value), "
        "substr(password_value,1,3) from logins").fetchall()
    for url, user, ln, pre in rows:
        print("%-45s | user=%-28r | enc=%-4s | pre=%r" % (url[:45], user, ln, pre))
    try:
        import cryptography  # noqa: F401
        print("cryptography: yes", cryptography.__version__)
    except Exception as exc:  # noqa: BLE001
        print("cryptography: no (%s)" % exc)
    try:
        import Crypto  # noqa: F401
        print("pycryptodome: yes")
    except Exception as exc:  # noqa: BLE001
        print("pycryptodome: no (%s)" % exc)


if __name__ == "__main__":
    main()
