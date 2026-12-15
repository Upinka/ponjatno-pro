#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Статистика Дзена из раздела «Статистика → Публикации».

    python scripts/dzen_stats.py              # собрать и показать сводку
    python scripts/dzen_stats.py --json       # сырые данные

Пишет:
    analytics/dzen_stats.json    последний срез (публикации + подписчики)
    analytics/dzen_history.jsonl история по дням

Берёт таблицу с показами, открытиями и дочитываниями (раздел
«Статистика → Публикации»), а не список публикаций — там есть все метрики.
Число подписчиков — со вкладки «Подписчики».

Требует Chrome с портом 9222 и открытую сессию Дзена.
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
STATS_URL = "https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/publications-stat"

JS_TAB = """(() => {
  const el = [...document.querySelectorAll('*')].find(x => x.children.length === 0 && (x.innerText||'').trim() === 'Публикации');
  if (el) { el.click(); return true; }
  return false;
})()"""

JS_ROWS = r"""(() => {
  const rows = [...document.querySelectorAll('tr')].filter(r => /Опубликовано/.test(r.innerText || ''));
  const seen = new Set();
  const out = [];
  for (const r of rows) {
    const text = r.innerText || '';
    const first = (text.split('\n').map(s => s.trim()).filter(Boolean)[0] || '');
    if (!first || seen.has(first)) continue;
    seen.add(first);
    out.push({title: first, text});
  }
  return JSON.stringify(out);
})()"""

JS_SUBS = r"""(() => {
  const m = (document.body.innerText || '').match(/(\d+)\s*[—-]\s*все подписчики/);
  return m ? parseInt(m[1], 10) : null;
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


def parse_row(text: str) -> dict:
    tail = text.split("Опубликовано")[-1]
    tail = tail.replace("\t", "\n")
    nums = []
    for token in re.split(r"[\n]+", tail):
        token = token.strip()
        if token and re.fullmatch(r"[\d\s]+", token):
            nums.append(int(token.replace(" ", "")))
    date = re.search(r"(\d{1,2}\s+(?:янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек))", text)
    return {
        "date": date.group(1) if date else "",
        "views": nums[0] if len(nums) > 0 else 0,
        "opens": nums[1] if len(nums) > 1 else 0,
        "reads": nums[2] if len(nums) > 2 else 0,
        "comments": nums[3] if len(nums) > 3 else 0,
        "likes": nums[4] if len(nums) > 4 else 0,
    }


def collect(tab, rounds: int = 14) -> tuple[list[dict], int | None]:
    """Прокручивает таблицу и ждёт подгрузки строк.

    Студия подгружает строки лениво; ждём, пока число строк перестанет
    расти. Сейчас источник отдаёт максимум 30 последних публикаций —
    остальные добираются историей срезов.
    """
    def count_rows() -> int:
        try:
            return int(tab.js("[...document.querySelectorAll('tr')].filter(r => /Опубликовано/.test(r.innerText||'')).length"))
        except Exception:
            return 0

    # ждём первичную загрузку таблицы
    for _ in range(15):
        if count_rows() >= 5:
            break
        time.sleep(1.0)

    best: dict[str, dict] = {}
    prev_count = -1
    stable = 0
    for i in range(rounds):
        raw = tab.js(JS_ROWS)
        rows = json.loads(raw) if isinstance(raw, str) else (raw or [])
        for r in rows:
            if r["title"] not in best:
                parsed = parse_row(r["text"])
                parsed["title"] = r["title"]
                best[r["title"]] = parsed
        cur = count_rows()
        if cur == prev_count:
            stable += 1
        else:
            stable = 0
        prev_count = cur
        if stable >= 3 and i >= 3:
            break
        # прокручиваем небольшими шагами и ждём подгрузку
        tab.js("window.scrollBy(0, Math.round(window.innerHeight * 0.8)); true")
        time.sleep(1.8)
    tab.js("window.scrollTo(0, 0); true")
    return list(best.values()), subs_value(tab)


def subs_value(tab) -> int | None:
    try:
        s = tab.js(JS_SUBS)
        return int(s) if s not in (None, "null", "") else None
    except Exception:
        return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()

    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена — откройте Студию в Chrome")
    tab = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    tab.goto(STATS_URL, wait=8)
    subs = None
    try:
        s = tab.js(JS_SUBS)
        subs = int(s) if s not in (None, "null", "") else None
    except Exception:
        subs = None
    tab.js(JS_TAB)
    time.sleep(6)
    rows, _ = collect(tab)

    titles, rub = title_map(), rubric_map()
    for r in rows:
        r["rubric"] = rubric_for(r["title"], titles, rub)

    ANALYTICS.mkdir(exist_ok=True)
    snapshot = {
        "collected": dt.datetime.now().isoformat(timespec="seconds"),
        "source": "Дзен → Статистика → Публикации",
        "subscribers": subs,
        "total": len(rows),
        "items": rows,
    }
    (ANALYTICS / "dzen_stats.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (ANALYTICS / "dzen_history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "day": dt.date.today().isoformat(),
            "collected": snapshot["collected"],
            "subscribers": subs,
            "total": len(rows),
            "views": sum(x["views"] for x in rows),
            "opens": sum(x["opens"] for x in rows),
            "reads": sum(x["reads"] for x in rows),
        }, ensure_ascii=False) + "\n")

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    print("Публикаций в таблице:", len(rows), "| подписчиков:", subs)
    print()
    print("Топ по показам:")
    for x in sorted(rows, key=lambda z: z["views"], reverse=True)[: a.top]:
        print("  %6d показов | %4d откр. | %4d дочит. | %s" % (x["views"], x["opens"], x["reads"], x["title"][:58]))

    by: dict[str, dict] = {}
    for x in rows:
        d = by.setdefault(x["rubric"], {"n": 0, "views": 0, "opens": 0, "reads": 0})
        for k in ("views", "opens", "reads"):
            d[k] += x[k]
        d["n"] += 1
    print()
    print("Комментарии и лайки (топ):")
    for x in sorted(rows, key=lambda z: (z.get("comments", 0), z.get("likes", 0)), reverse=True)[:8]:
        if not x.get("comments") and not x.get("likes"):
            continue
        print("  %3d комм. | %3d лайк. | %s" % (x.get("comments", 0), x.get("likes", 0), x["title"][:60]))
    print("  всего: комментариев %d, лайков %d"
          % (sum(x.get("comments", 0) for x in rows), sum(x.get("likes", 0) for x in rows)))
    print()
    print("По рубрикам:")
    for k, v in sorted(by.items(), key=lambda kv: kv[1]["views"], reverse=True):
        pct = (v["reads"] / v["opens"] * 100) if v["opens"] else 0
        ctr = (v["opens"] / v["views"] * 100) if v["views"] else 0
        print("  %-16s n=%3d показов=%7d открытий=%5d (%4.1f%%) дочитываний=%5d (%4.1f%%)"
              % (k, v["n"], v["views"], v["opens"], ctr, v["reads"], pct))


if __name__ == "__main__":
    main()
