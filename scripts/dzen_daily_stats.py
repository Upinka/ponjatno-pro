#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ежедневная статистика Дзена за прошедший день + рубрика дня.

    python scripts/dzen_daily_stats.py             # взять отчёт Дзена за вчера, посчитать и показать
    python scripts/dzen_daily_stats.py --date 2026-12-19
    python scripts/dzen_daily_stats.py --show     # показать последний расчёт

Откуда цифры: Дзен → Статистика → Публикации → кнопка «Отчёт».
Это XLS-выгрузка по дате события: from=to=вчера, поля: показы, открытия,
дочитывания, комментарии, подписки, лайки, время просмотра.

Что считаем:
  * итоги дня: просмотры (показы), открытия, дочитывания, комментарии, лайки, подписки;
  * по каждой публикации — её метрики; рубрика берётся из content/ по заголовку;
  * по рубрикам — суммы метрик;
  * «рубрика дня» — рубрика с максимальной суммой долей по четырём критериям
    (просмотры, дочитывания, комментарии, лайки): индекс = Σ метрика/итог по всем рубрикам.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

ANALYTICS = ROOT / "analytics"
REPORTS = ANALYTICS / "reports"
LAST = ANALYTICS / "dzen_daily.json"
HIST = ANALYTICS / "dzen_daily_history.jsonl"

API = "https://dzen.ru/editor-api/v2/publisher-publications-rich-stat-xls"
PUB = "6b03b148397a0d2ee6fd26d9"
FIELDS = ("typeSpecificViews", "pageViews", "impressions", "comments", "subscriptions",
          "likes", "stellaSuperLikes", "impressionsByIntegration",
          "pageViewsByIntegration", "typeSpecificViewsByIntegration",
          "sumInvolvedViewTimeSec", "sumInvolvedViewTimeSecByIntegration")
METRICS = (("views", "Просмотры"), ("reads", "Дочитывания"),
           ("comments", "Комментарии"), ("likes", "Лайки"))


def report_url(day: str) -> str:
    q = "filterType=by-event&publisherId=%s&from=%s&to=%s&" % (PUB, day, day)
    q += "&".join("fields=%s" % f for f in FIELDS)
    return API + "?" + q


def fetch_report(day: str) -> pathlib.Path:
    """Скачиваем XLS через CDP: fetch внутри вкладки Дзена (авторизованная сессия)."""
    import cdp

    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена — откройте Студию в Chrome")
    tab = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    url = report_url(day)
    js = """(async () => { const r = await fetch(%s); const b = await r.arrayBuffer();
      const u = new Uint8Array(b); let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
      return JSON.stringify({status: r.status, ct: r.headers.get('content-type'), b64: btoa(s)}); })()""" % json.dumps(url)
    raw = str(tab.js(js))
    try:
        d = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("отчёт не скачался: " + str(raw)[:200])
    if d.get("status") != 200 or not d.get("b64"):
        raise SystemExit("отчёт не скачался: status=%s" % d.get("status"))
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / ("%s.xlsx" % day)
    out.write_bytes(base64.b64decode(d["b64"]))
    return out


def _num(v) -> int:
    try:
        return int(round(float(v)))
    except Exception:
        return 0


def parse_report(path: pathlib.Path) -> dict:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    header = [str(x or "").strip() for x in rows[2]]
    col = {name: i for i, name in enumerate(header)}
    i_title = col.get("Публикация", 3)
    i_views = col.get("Показы", 5)
    i_opens = col.get("Открытия", 6)
    i_reads = col.get("Дочитывания и просмотры", 7)
    i_time = col.get("Время просмотра в минутах", 8)
    i_comments = col.get("Комментарии", 9)
    i_subs = col.get("Подписки", 10)
    i_likes = col.get("Лайки", 11)

    totals = {}
    items = []
    for r in rows[3:]:
        if not r or r[i_title] in (None, ""):
            continue
        title = str(r[i_title]).strip()
        rec = {
            "title": title,
            "views": _num(r[i_views] if i_views < len(r) else 0),
            "opens": _num(r[i_opens] if i_opens < len(r) else 0),
            "reads": _num(r[i_reads] if i_reads < len(r) else 0),
            "minutes": _num(r[i_time] if i_time < len(r) else 0),
            "comments": _num(r[i_comments] if i_comments < len(r) else 0),
            "subs": _num(r[i_subs] if i_subs < len(r) else 0),
            "likes": _num(r[i_likes] if i_likes < len(r) else 0),
        }
        if title.lower().startswith("всего"):
            totals = rec
        else:
            items.append(rec)
    return {"totals": totals, "items": items, "header": header}


def annotate(items: list[dict]) -> None:
    import dzen_stats as ds

    titles, rub = ds.title_map(), ds.rubric_map()

    def guess(title: str) -> str:
        r = ds.rubric_for(title, titles, rub)
        if r and r != "?":
            return r
        # мягкое совпадение: по началу заголовка
        n = ds.normalize(title)
        for t, slug in titles.items():
            nt = ds.normalize(t)
            if nt[:18] and (nt[:18] in n or n[:18] in nt):
                return rub.get(slug, "?")
        # ещё мягче: пересечение слов заголовка (Дзен иногда меняет формулировку)
        stop = {"что", "и", "в", "на", "с", "как", "год", "года", "для", "по", "не"}
        tw = set(n.split()) - stop
        best, best_s = None, 0.0
        for t, slug in titles.items():
            ow = (set(ds.normalize(t).split()) - stop) | tw
            ov = len(tw & (set(ds.normalize(t).split()) - stop)) / max(1, len(ow))
            if ov > best_s:
                best, best_s = slug, ov
        if best and best_s >= 0.5:
            return rub.get(best, "?")
        return "?"

    for it in items:
        it["rubric"] = guess(it["title"])


def compute(items: list[dict], totals: dict, day: str) -> dict:
    by: dict[str, dict] = {}
    for it in items:
        r = by.setdefault(it["rubric"], {"n": 0, "views": 0, "reads": 0,
                                          "comments": 0, "likes": 0, "subs": 0, "opens": 0})
        r["n"] += 1
        for k in ("views", "reads", "comments", "likes", "subs", "opens"):
            r[k] += it[k]
    t4 = {k: sum(r[k] for r in by.values()) for k, _ in METRICS}
    ranked = []
    for slug, r in by.items():
        score = sum((r[k] / t4[k]) if t4[k] else 0 for k, _ in METRICS)
        ranked.append({"rubric": slug, "score": round(score, 3), **r})
    ranked.sort(key=lambda z: (z["score"], z["views"]), reverse=True)
    return {
        "day": day,
        "computed": dt.datetime.now().isoformat(timespec="seconds"),
        "totals": {
            "views": totals.get("views", sum(i["views"] for i in items)),
            "opens": totals.get("opens", sum(i["opens"] for i in items)),
            "reads": totals.get("reads", sum(i["reads"] for i in items)),
            "comments": totals.get("comments", sum(i["comments"] for i in items)),
            "likes": totals.get("likes", sum(i["likes"] for i in items)),
            "subs": totals.get("subs", sum(i["subs"] for i in items)),
            "minutes": totals.get("minutes", 0),
        },
        "rubrics": ranked,
        "rubric_of_day": ranked[0]["rubric"] if ranked else None,
        "top_publications": sorted(items, key=lambda z: (z["views"], z["reads"]), reverse=True)[:5],
        "items": items,
    }


RUBRIC_TITLES = {
    "dom-i-byt": "Дом и быт", "rabota-i-dohod": "Работа и доход", "igry": "Игры",
    "karta-i-put": "Авто и путь", "ii-instrumenty": "Нейросети и ИИ", "muzyka": "Музыка",
    "novyj-god": "Новый год", "novosti": "Новости",
}


def show(res: dict) -> None:
    t = res["totals"]
    print("Дзен за %s (по дате события)" % res["day"])
    print("  просмотры (показы): %d | открытия: %d | дочитывания: %d | комментарии: %d | лайки: %d | подписки: %d"
          % (t["views"], t["opens"], t["reads"], t["comments"], t["likes"], t["subs"]))
    print("  по рубрикам (индекс = сумма долей по 4 критериям):")
    for r in res["rubrics"]:
        print("   %-14s %-16s индекс=%.2f  просм=%5d  дочит=%4d  комм=%3d  лайк=%3d  подп=%2d"
              % (r["rubric"], RUBRIC_TITLES.get(r["rubric"], "?"), r["score"],
                 r["views"], r["reads"], r["comments"], r["likes"], r["subs"]))
    print("  РУБРИКА ДНЯ: %s" % RUBRIC_TITLES.get(res["rubric_of_day"], res["rubric_of_day"]))
    for p in res["top_publications"]:
        print("    %5d просм | %4d дочит | %d комм | %d лайк | %s"
              % (p["views"], p["reads"], p["comments"], p["likes"], p["title"][:70]))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--show" in sys.argv:
        if LAST.exists():
            show(json.loads(LAST.read_text(encoding="utf-8")))
        else:
            print("расчёта ещё нет")
        return
    day = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    if "--date" in sys.argv:
        day = sys.argv[sys.argv.index("--date") + 1]

    path = fetch_report(day)
    print("отчёт сохранён:", path.relative_to(ROOT), "| %d байт" % path.stat().st_size)
    data = parse_report(path)
    annotate(data["items"])
    res = compute(data["items"], data["totals"], day)
    LAST.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with HIST.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: res[k] for k in ("day", "computed", "totals", "rubric_of_day")}, ensure_ascii=False) + "\n")
    show(res)


if __name__ == "__main__":
    main()
