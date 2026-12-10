#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Раскладывает готовые материалы по пустым слотам на сегодня+завтра.

    python scripts/dzen_fill_slots.py [--dry]

Слоты: 09:00, 13:00, 18:00, 22:00 (МСК) на сегодня и завтра, только будущие.
Источник правды о занятости — список «Ожидают публикации» в студии.
Правила: один материал — один слот, повторно ничего не назначается;
после двух капч подряд раскладка останавливается.
Итог печатается последней строкой JSON (по ключу SUMMARY:).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

PY = sys.executable
MSK = dt.timezone(dt.timedelta(hours=3))
CHANNEL = "6b03b148397a0d2ee6fd26d9"
SLOTS = ((9, 0), (13, 0), (18, 0), (22, 0))


def sh(args: list[str], timeout: int = 300) -> str:
    r = subprocess.run([PY] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT),
                       timeout=timeout)
    return (r.stdout or "") + (r.stderr or "")


def pending() -> list[dict]:
    """Отложенные: id + время публикации (мс epoch)."""
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена в Chrome")
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    js = """(async () => {
      const r = await fetch('/editor-api/v3/publications?publisherId=%s&state=pending&take=100&pageSize=100&view=list',
        {headers: {'x-csrf-token': window._csrfToken || ''}, credentials: 'include'});
      const d = await r.json().catch(() => ({}));
      const list = d.publications || d.items || d.drafts || [];
      return JSON.stringify(list.map(p => ({id: p.id || '', at: p.publishTime || 0})));
    })()""" % CHANNEL
    raw = t.js(js) or "[]"
    try:
        return [x for x in json.loads(raw) if isinstance(x, dict)]
    except Exception:  # noqa: BLE001
        return []


def ready() -> list[dict]:
    out = sh(["scripts/dzen_publish_api.py", "dry-run"], timeout=420)
    items, inside = [], False
    for line in out.splitlines():
        if "Готовы к публикации" in line:
            inside = True
            continue
        if "Исключено" in line or "План по слотам" in line or "Ждёт подтверждения" in line:
            inside = False
            continue
        if inside:
            m = re.search(r"([0-9a-f]{24})\s+\d+\s+зн\.\s+\|\s+(.+)$", line)
            if m:
                items.append({"id": m.group(1), "title": m.group(2).strip()})
    return items


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dry = "--dry" in sys.argv
    now = dt.datetime.now(MSK)

    sched = pending()
    taken = {p["id"] for p in sched}
    busy = {int(p["at"]) // 1000 for p in sched if p.get("at")}

    slots: list[dt.datetime] = []
    for off in (0, 1):
        day = (now + dt.timedelta(days=off)).date()
        for hh, mm in SLOTS:
            when = dt.datetime.combine(day, dt.time(hh, mm), tzinfo=MSK)
            if when > now + dt.timedelta(minutes=10):
                slots.append(when)
    free = [w for w in slots if int(w.timestamp()) not in busy]

    print("отложено сейчас: %d | слотов в горизонте: %d | свободно: %d"
          % (len(sched), len(slots), len(free)))

    pool = [r for r in ready() if r["id"] not in taken]
    print("готовых и не занятых материалов: %d" % len(pool))

    plan = []
    for when in free:
        if not pool:
            break
        plan.append((when, pool.pop(0)))

    results = []
    captcha_streak = 0
    for when, item in plan:
        at = when.strftime("%Y-%m-%d %H:%M")
        if dry:
            print("  (dry) %s <- %s %s" % (at, item["id"][:8], item["title"][:40]))
            results.append({"at": at, "id": item["id"], "status": "dry"})
            continue
        out = sh(["scripts/dzen_publish_api.py", "schedule", "--at", at,
                  "--pubid", item["id"]], timeout=420)
        # успех подтверждаем только фактическим появлением в «Ожидают публикации»:
        # печать «отложенная публикация» случается ДО запроса, а API может ответить 404
        confirmed = any(p["id"] == item["id"] for p in pending())
        if confirmed:
            status = "scheduled"
        elif "КАПЧА" in out:
            status = "captcha"
        else:
            detail = ""
            for line in out.splitlines():
                if "detail" in line or "нет публикации" in line or "error" in line.lower():
                    detail = line.strip()[:120]
            status = "error" + (": " + detail if detail else "")
        print("  %s <- %-40s %s" % (at, item["title"][:40], status))
        results.append({"at": at, "id": item["id"], "title": item["title"],
                        "status": status})
        if status == "captcha":
            captcha_streak += 1
            if captcha_streak >= 2:
                print("  подряд две капчи — останов")
                break
        else:
            captcha_streak = 0

    left = len(free) - sum(1 for r in results if r["status"] == "scheduled")
    empty = [w.strftime("%d.%m %H:%M") for w in slots
             if int(w.timestamp()) not in busy
             and not any(r.get("at") == w.strftime("%Y-%m-%d %H:%M")
                         and r["status"] == "scheduled" for r in results)]
    summary = {"now": now.strftime("%Y-%m-%d %H:%M"),
               "slots_total": len(slots), "slots_free_before": len(free),
               "filled": sum(1 for r in results if r["status"] == "scheduled"),
               "left_empty": len(empty), "empty": empty,
               "captcha": sum(1 for r in results if r["status"] == "captcha"),
               "ready_left": len(pool), "results": results}
    print("SUMMARY: " + json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
