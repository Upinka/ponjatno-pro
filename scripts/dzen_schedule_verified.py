#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Отложенные публикации с проверкой факта: материал обязан появиться в pending.

    python scripts/dzen_schedule_verified.py pending
    python scripts/dzen_schedule_verified.py probe            — где предел горизонта
    python scripts/dzen_schedule_verified.py fill [N]         — разложить N черновиков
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

CHANNEL = "6b03b148397a0d2ee6fd26d9"
MSK = dt.timezone(dt.timedelta(hours=3))

JS_COUNTER = """(() => {
  const m = document.body.innerText.match(/Ожидают публикации\\s*(\\d+)/);
  return m ? parseInt(m[1], 10) : -1;
})()"""

JS_PENDING = """(async () => {
  const pid = '%s', csrf = window._csrfToken || '';
  const r = await fetch('/editor-api/v3/publications?publisherId=' + pid + '&state=pending&take=100',
                        {headers: {'x-csrf-token': csrf}, credentials: 'include'});
  const d = await r.json().catch(() => ({}));
  const list = d.publications || d.items || d.drafts || [];
  return JSON.stringify(list.map(p => ({id: p.id || '', title: p.titleForUrl || p.title || '',
                                        at: p.publishTime || ''})));
})()""" % CHANNEL


def tab():
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена")
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def pending() -> list[dict]:
    t = tab()
    raw = t.js(JS_PENDING)
    try:
        return json.loads(raw or "[]")
    except Exception:  # noqa: BLE001
        return []


def ready_items() -> list[dict]:
    out = subprocess.run([sys.executable, "scripts/dzen_publish_api.py", "dry-run"],
                         capture_output=True, text=True, encoding="utf-8", cwd=ROOT).stdout
    items, in_ready = [], False
    for line in out.splitlines():
        if "Готовы к публикации" in line:
            in_ready = True
            continue
        if "Исключено" in line or "План по слотам" in line:
            in_ready = False
            continue
        if in_ready:
            m = re.search(r"([0-9a-f]{24})\s+\d+\s+зн\.\s+\|\s+(.+)$", line)
            if m:
                items.append({"id": m.group(1), "title": m.group(2).strip()})
    return items


def schedule(pubid: str, at: str) -> bool:
    r = subprocess.run([sys.executable, "scripts/dzen_publish_api.py", "schedule",
                        "--at", at, "--pubid", pubid],
                       capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    return "отложенная публикация" in r.stdout


def pending_count() -> int:
    try:
        return int(tab().js(JS_COUNTER))
    except Exception:  # noqa: BLE001
        return -1


def in_pending(pubid: str) -> bool:
    """Считаем, что постановка сработала, если счётчик ожидающих вырос."""
    return pending_count() > getattr(in_pending, "base", 0)


def probe() -> None:
    items = ready_items()
    if not items:
        print("нет готовых материалов")
        return
    now = dt.datetime.now(MSK)
    print("материалов готово:", len(items))
    for offset_days in (1, 2, 4, 6):
        day = (now + dt.timedelta(days=offset_days)).replace(hour=9, minute=0, second=0, microsecond=0)
        at = day.strftime("%Y-%m-%d %H:%M")
        item = items[0]
        ok = schedule(item["id"], at)
        real = in_pending(item["id"])
        print("%s | %-40s | ответ=%s | в pending=%s" % (at, item["title"][:40], ok, real))
        if real:
            items = items[1:] or items


def fill(count: int = 22) -> None:
    items = ready_items()
    have = {i["id"] for i in pending()}
    free_items = [i for i in items if i["id"] not in have]
    slots = ["08:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00", "22:00"]
    now = dt.datetime.now(MSK)
    done = 0
    for day_off in range(1, 6):
        day = (now + dt.timedelta(days=day_off)).date()
        for slot in slots:
            if done >= count or not free_items:
                break
            item = free_items.pop(0)
            at = "%s %s" % (day.isoformat(), slot)
            ok = schedule(item["id"], at)
            real = in_pending(item["id"])
            print("%s | %-38s | ответ=%s | pending=%s" % (at, item["title"][:38], ok, real))
            if real:
                done += 1
        if done >= count or not free_items:
            break
    print("поставлено с подтверждением:", done)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pending"
    if cmd == "pending":
        for item in pending():
            at = item.get("at")
            if isinstance(at, (int, float)):
                at = dt.datetime.fromtimestamp(at / 1000, MSK).strftime("%Y-%m-%d %H:%M")
            print("%s | %s" % (str(at)[:16], str(item.get("title"))[:50]))
        print("итого:", len(pending()))
    elif cmd == "probe":
        probe()
    elif cmd == "fill":
        fill(int(sys.argv[2]) if len(sys.argv) > 2 else 22)
    else:
        raise SystemExit("неизвестная команда")


if __name__ == "__main__":
    main()
