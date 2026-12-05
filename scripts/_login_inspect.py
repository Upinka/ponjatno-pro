#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инспекция сохранённых логинов Chrome (только чтение копии базы)."""
from __future__ import annotations

import sqlite3
import sys

DB = r"F:\ProjectDeepSeek\dzen-portal\logs\_login_data.db"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    con = sqlite3.connect(DB)
    cur = con.cursor()
    rows = cur.execute(
        "select origin_url, username_value, length(encrypted_value), "
        "hex(substr(encrypted_value,1,3)) from logins").fetchall()
    for url, user, ln, pre in rows:
        print("%s | user=%r | enc_len=%s | prefix=%s" % (url, user, ln, pre))
    print("total:", len(rows))


if __name__ == "__main__":
    main()
