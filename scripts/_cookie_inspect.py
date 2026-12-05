#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Что реально лежит в базе cookie Chrome по Дзену/Яндексу."""
from __future__ import annotations

import sqlite3
import sys

DB = r"F:\ProjectDeepSeek\dzen-portal\logs\_cookies.db"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    con = sqlite3.connect(DB)
    rows = con.execute(
        "select host_key, name, length(value), length(encrypted_value), "
        "substr(encrypted_value, 1, 3), expires_utc from cookies "
        "where host_key like '%dzen%' or host_key like '%yandex%' "
        "order by host_key, name").fetchall()
    for host, name, vlen, elen, pre, exp in rows:
        print("%-22s %-24s v=%-3d enc=%-4d pre=%r exp=%s"
              % (host, name, vlen, elen, pre, exp))
    print("total:", len(rows))


if __name__ == "__main__":
    main()
