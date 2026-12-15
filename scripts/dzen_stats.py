#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор статистики публикаций из Студии Дзена (показы, открытия, дочитывания).

    python scripts/dzen_stats.py            # собрать и показать сводку
    python scripts/dzen_stats.py --json     # сырые данные

Пишет analytics/dzen_stats.json (последний срез) и analytics/dzen_history.jsonl
(история по дням). Рубрика определяется по совпадению заголовка с локальной
статьёй сайта.

Требует запущенный Chrome с портом 9222 и открытую сессию Дзена.

Известное ограничение: таблица Студии отдаёт только последние ~30 публикаций
без явной пагинации; старые материалы в срез не попадают. Это отмечается
в поле "coverage".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cdp  # noqa: E402

ANALYTICS = ROOT / "analytics"
URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"

JS = r"""(() => {
  const out = [];
  const seen = new Set();
  const rows = [...document.querySelectorAll('[role=row], tr, [class*=row]')]
    .filter(r => r.querySelector('h2') && /(\d{1,2})\s+(янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)/.test(r.innerText || ''));
  for (const r of rows) {
    const title = (r.querySelector('h2').innerText || '').trim();
    if (!title || seen.has(title)) continue;
    seen.add(title);
    const text = (r.innerText || '').replace(/\s+/g, ' ');
    const date = (text.match(/(\d{1,2})\s+(янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)/) || [''])[0];
    const worm = r.querySelector('[class*=stat-worm__value]');
    const views = worm ? (parseInt((worm.innerText || '').replace(/\s/g, ''), 10) || 0) : 0;
    const cells = [...r.querySelectorAll('*')]
      .filter(el => el.children.length === 0 && /^\d[\d\s]*$/.test((el.innerText || '').trim())
                    && el.getBoundingClientRect().left > 900)
      .map(el => ({x: Math.round(el.getBoundingClientRect().left / 10),
                   v: parseInt((el.innerText || '').replace(/\s/g, ''), 10)}))
      .filter(o => !isNaN(o.v));
    const map = {};
    for (const c of cells) if (!(c.x in map)) map[c.x] = c.v;
    const nums = Object.keys(map).map(Number).sort((a, b) => a - b).map(k => map[k]);
    out.push({title, date, views, nums});
  }
  return JSON.stringify(out);
})()"""


def rubric_map() -> dict[str, str]:
    return {p.stem: p.parent.name for p in (ROOT / "content").rglob("*.md")}


def title_map() -> dict[str, str]:
    out = {}
    for p in (ROOT / "content").rglob("*.md"):
        t = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^title:\s*(.+)$", t, re.M)
        if m:
            out[m.group(1).strip().strip('"').strip("'")] = p.stem
    return out


def normalize(s: str) -> str:
    s = s.lower().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^a-zа-я0-9 ]+", " ", s)).strip()


def rubric_for(title: str, titles: dict[str, str], rub: dict[str, str]) -> str:
    n = normalize(title)
    for t, slug in titles.items():
        nt = normalize(t)
        if n[:28] == nt[:28] or nt[:28] in n:
            return rub.get(slug, "?")
    return "?"


def collect(tab, rounds: int = 8) -> list[dict]:
    best: dict[str, dict] = {}
    for i in range(rounds):
        raw = tab.js(JS)
        rows = json.loads(raw) if isinstance(raw, str) else (raw or [])
        for r in rows:
            best.setdefault(r["title"], r)
        if i < rounds - 1:
            tab.js("window.scrollTo(0, document.body.scrollHeight); true")
            time.sleep(1.4)
    return list(best.values())


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=60)
    a = ap.parse_args()

    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена — откройте Студию в Chrome")
    tab = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    tab.goto(URL, wait=7)
    rows = collect(tab)

    titles, rub = title_map(), rubric_map()
    stat = []
    for r in rows:
        nums = r.get("nums") or []
        stat.append({
            "title": r["title"], "date": r.get("date", ""),
            "views": r.get("views", 0),
            "opens": nums[0] if len(nums) > 0 else 0,
            "reads": nums[1] if len(nums) > 1 else 0,
            "comments": nums[2] if len(nums) > 2 else 0,
            "likes": nums[3] if len(nums) > 3 else 0,
            "rubric": rubric_for(r["title"], titles, rub),
        })

    ANALYTICS.mkdir(exist_ok=True)
    snapshot = {
        "collected": dt.datetime.now().isoformat(timespec="seconds"),
        "coverage": "последние %d публикаций (таблица Студии без пагинации)" % len(stat),
        "total": len(stat),
        "items": stat,
    }
    (ANALYTICS / "dzen_stats.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (ANALYTICS / "dzen_history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"day": dt.date.today().isoformat(),
                            "collected": snapshot["collected"], "total": len(stat),
                            "views": sum(x["views"] for x in stat),
                            "reads": sum(x["reads"] for x in stat),
                            "opens": sum(x["opens"] for x in stat)}, ensure_ascii=False) + "\n")

    if a.json:
        print(json.dumps(stat, ensure_ascii=False, indent=2))
        return

    print("Собрано публикаций:", len(stat))
    print("Топ по показам:")
    for x in sorted(stat, key=lambda z: z["views"], reverse=True)[: a.limit - 48]:
        print("  %6d показов | %4d откр. | %4d дочит. | %s" % (x["views"], x["opens"], x["reads"], x["title"][:60]))

    by: dict[str, dict] = {}
    for x in stat:
        d = by.setdefault(x["rubric"], {"n": 0, "views": 0, "opens": 0, "reads": 0})
        for k in ("views", "opens", "reads"):
            d[k] += x[k]
        d["n"] += 1
    print()
    print("По рубрикам:")
    for k, v in sorted(by.items(), key=lambda kv: kv[1]["views"], reverse=True):
        pct = (v["reads"] / v["opens"] * 100) if v["opens"] else 0
        print("  %-16s n=%3d показов=%7d открытий=%5d дочитываний=%5d (%4.1f%%)"
              % (k, v["n"], v["views"], v["opens"], v["reads"], pct))


if __name__ == "__main__":
    main()
