#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Финальная проверка канала: опубликованное, обложки, текст, дубли.

    python scripts/qa_report.py

Пишет reports/qa-<дата>.md и dzen-manual/qa_state.json. Ничего не меняет.
"""

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa: E402

REPORTS = ROOT / "reports"
NORM = re.compile(r"[^\wа-яё]+", re.I)


def norm(text: str) -> str:
    return NORM.sub(" ", (text or "").lower()).strip()


def text_of(pub) -> str:
    cs = (((pub.get("content") or {}).get("articleContent") or {}).get("contentState"))
    if not isinstance(cs, str):
        return ""
    try:
        state = json.loads(cs)
    except Exception:
        return ""
    return "\n".join(str(b.get("text") or "") for b in state.get("blocks") or [])


def main() -> None:
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    live = m.fetch_live_published(t)
    print("опубликовано в студии:", len(live))

    rows = []
    for it in live:
        pubid = it.get("pubid")
        pub, _, kind = m.get_publication(t, pubid)
        prev = ((pub or {}).get("content") or {}).get("preview") or {}
        img = prev.get("image") or {}
        body = text_of(pub)
        private = (pub or {}).get("privateData") or {}
        rows.append({
            "pubid": pubid,
            "title": (prev.get("title") or it.get("title") or "").strip(),
            "url": it.get("url"),
            "status": (private.get("status") or it.get("status") or ""),
            "cover": bool(img.get("id")),
            "cover_id": img.get("id") or "",
            "chars": len(body),
            "head200": norm(body)[:200],
            "tags": (private.get("tags") or []),
        })

    # дубли: нормализованный заголовок / первые 200 знаков
    dupes = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if norm(a["title"]) and norm(a["title"]) == norm(b["title"]):
                dupes.append({"kind": "title", "a": a["pubid"], "b": b["pubid"],
                              "title": a["title"]})
            elif a["head200"] and a["head200"] == b["head200"]:
                dupes.append({"kind": "head200", "a": a["pubid"], "b": b["pubid"],
                              "title": a["title"]})

    no_cover = [r for r in rows if not r["cover"]]
    short = [r for r in rows if r["chars"] < 400]
    banned = [r for r in rows if r["status"] != "published"]

    now = dt.datetime.now(m.sk) if False else dt.datetime.now()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    lines = ["# Проверка публикаций канала «Понятно про»", "", "Дата: %s" % stamp, "",
             "Опубликовано в студии: **%d**" % len(rows), "",
             "| Обложка | Знаков | Статус | Заголовок |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda x: x["title"]):
        lines.append("| %s | %d | %s | %s |" % (
            "есть" if r["cover"] else "**НЕТ**", r["chars"], r["status"],
            (r["title"] or "")[:70]))
    lines += ["", "## Итоги", ""]
    lines.append("- без обложки: **%d**" % len(no_cover))
    for r in no_cover:
        lines.append("  - %s — %s" % (r["pubid"], (r["title"] or "")[:60]))
    lines.append("- короче 400 знаков: **%d**" % len(short))
    for r in short:
        lines.append("  - %s — %d зн. — %s" % (r["pubid"], r["chars"], (r["title"] or "")[:50]))
    lines.append("- не в статусе published: **%d**" % len(banned))
    for r in banned:
        lines.append("  - %s — %s — %s" % (r["pubid"], r["status"], (r["title"] or "")[:50]))
    lines.append("- дубли: **%d**" % len(dupes))
    for d in dupes:
        lines.append("  - %s: %s / %s — %s" % (d["kind"], d["a"], d["b"], d["title"][:50]))

    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / ("qa-%s.md" % now.strftime("%Y%m%d"))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    m.atomic_write_json(ROOT / "dzen-manual" / "qa_state.json",
                        {"checked_at": stamp, "published": len(rows), "rows": rows,
                         "dupes": dupes, "no_cover": [r["pubid"] for r in no_cover],
                         "short": [r["pubid"] for r in short]})
    print("\n".join(lines[-8:]))
    print("\nотчёт:", out)


if __name__ == "__main__":
    main()
