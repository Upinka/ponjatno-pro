#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Прогон JS-выражения из файла на вкладке по подстроке URL, вывод в файл.

    python scripts/_js.py <url-substr> <expr-file.js> <out-file.txt>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sub, expr_file, out = sys.argv[1], sys.argv[2], sys.argv[3]
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    hits = [t for t in pages if sub in (t.get("url") or "")]
    chosen = (hits or pages)[0]
    print("tab:", (chosen.get("url") or "")[:140])
    t = cdp.Tab(chosen["webSocketDebuggerUrl"])
    expr = Path(expr_file).read_text(encoding="utf-8")
    val = t.js(expr)
    text = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, indent=1)
    Path(out).write_text(text or "", encoding="utf-8")
    print("->", out, len(text or ""), "байт")


if __name__ == "__main__":
    main()
