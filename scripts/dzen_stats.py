#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор статистики публикаций из Студии Дзена (показы, открытия, дочитывания).

    python scripts/dzen_stats.py            # собрать и показать сводку
    python scripts/dzen_stats.py --json     # вывести сырые данные

Данные складываются в analytics/dzen_stats.json (последний срез) и
analytics/dzen_history.jsonl (история по дням). Рубрика определяется по
совпадению заголовка с локальной статьёй сайта.

Требует запущенный Chrome с портом 9222 и открытую сессию Дзена.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cdp  # noqa: E402

ANALYTICS = ROOT / "analytics"
URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"

JS = r"""(() => {
  const rows = [...document.querySelectorAll('[role=row], tr, [class*=row]')]
    .filter(r => r.querySelector('h2') && /(\d{1,2})\s+(янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)/.test(r.innerText || ''));
  const seen = new Set();
  const out = [];
  for (const r of rows) {
    const h2 = r.querySelector('h2');
    const title = (h2.innerText || '').trim();
    if (!title || seen.has(title)) continue;
    seen.add(title);
    const text = (r.innerText || '').replace(/\s+/g, ' ');
    const date = (text.match(/(\d{1,2})\s+(янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)/) || [''])[0];
    const vals = [...r.querySelectorAll('[class*=stat-worm__value]')]
      .map(el => (el.innerText || '').trim()).filter(t => /^\d[\d\s]*$/.test(t));
    // оставляем только листовые значения (без вложенных)
    const uniq = [];
    for (const v of vals) if (!uniq.includes(v)) uniq.push(v);
    out.push({title, date, nums: uniq.map(x => parseInt(x.replace(/\s/g, ''), 10))});
  }
  return JSON.stringify(out);
})()"""


def load_titles() -> dict[str, str]:
    """Заголовок статьи сайта -> slug."""
    map_ = {}
    for p in (ROOT / "content").rglob("*.md"):
        t = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^title:\s*(.+)$", t, re.M)
        if m:
            map_[m.group(1).strip().strip('"').strip("'")] = p.stem
    return map_


def normalize(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_rubric(title: str, titles: dict[str, str], rubric_of: dict[str, str]) -> str:
    n = normalize(title)
    for t, slug in titles.items():
        nt = normalize(t)
        if n[:30] == nt[:30] or nt[:30] in n:
            return rubric_of.get(slug, "?")
    return "?"


def rubric_map() -> dict[str, str]:
    out = {}
    for p in (ROOT / "content").rglob("*.md"):
        out[p.stem] = p.parent.name
    return out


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
    raw = tab.js(JS)
    rows = json.loads(raw) if isinstance(raw, str) else raw

    titles = load_titles()
    rub = rubric_map()
    stat = []
    for r in rows:
        nums = r.get("nums") or []
        views = nums[1] if len(nums) > 1 else (nums[0] if nums else 0)
        opens = nums[2] if len(nums) > 2 else 0
        reads = nums[3] if len(nums) > 3 else 0
        stat.append({
            "title": r["title"], "date": r.get("date", ""),
            "views": views, "opens": opens, "reads": reads,
            "rubric": match_rubric(r["title"], titles, rub),
        })

    ANALYTICS.mkdir(exist_ok=True)
    snapshot = {
        "collected": dt.datetime.now().isoformat(timespec="seconds"),
        "total": len(stat),
        "items": stat,
    }
    (ANALYTICS / "dzen_stats.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    day = dt.date.today().isoformat()
    with (ANALYTICS / "dzen_history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"day": day, "collected": snapshot["collected"],
                            "total": len(stat),
                            "views": sum(x["views"] for x in stat),
                            "reads": sum(x["reads"] for x in stat)}, ensure_ascii=False) + "\n")

    if a.json:
        print(json.dumps(stat, ensure_ascii=False, indent=2))
        return

    top = sorted(stat, key=lambda x: x["views"], reverse=True)[: a.limit]
    print("Собрано публикаций:", len(stat))
    print()
    print("Топ по показам:")
    for x in top[:12]:
        print("  %6d показов | %4d откр. | %4d дочит. | %s" % (x["views"], x["opens"], x["reads"], x["title"][:58]))

    by = {}
    for x in stat:
        d = by.setdefault(x["rubric"], {"n": 0, "views": 0, "opens": 0, "reads": 0})
        d["n"] += 1
        d["views"] += x["views"]
        d["opens"] += x["opens"]
        d["reads"] += x["reads"]
    print()
    print("По рубрикам:")
    for k, v in sorted(by.items(), key=lambda kv: kv[1]["views"], reverse=True):
        dr = (v["reads"] / v["opens"] * 100) if v["opens"] else 0
        print("  %-16s n=%3d показов=%7d открытий=%5d дочитываний=%5d (%4.1f%% от открытий)"
              % (k, v["n"], v["views"], v["opens"], v["reads"], dr))


if __name__ == "__main__":
    main()
