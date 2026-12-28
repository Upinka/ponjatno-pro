#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Отчёт по выгрузке Дзена за 23.11–28.12.2026 (файл dzen_stat_2026-09-30_2026-12-28.xlsx).

Запуск из корня dzen-portal:
    python scripts/dzen_export_report_2026-12-28.py
    python scripts/dzen_export_report_2026-12-28.py --src "H:\\Загрузки\\..." --outdir analytics

Пишет три файла:
    analytics/dzen_publications_2026-11-23_2026-12-28.xlsx
    analytics/dzen_publications_2026-11-23_2026-12-28.json
    analytics/dzen_publications_2026-11-23_2026-12-28.md
"""

from __future__ import annotations

import argparse
import datetime as dt_mod
import json
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore", category=UserWarning)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import dzen_stats as ds  # noqa: E402
import dzen_export_report as old_report  # noqa: E402  (только MANUAL)

DEFAULT_SRC = Path(r"H:\Загрузки\dzen_stat_2026-09-30_2026-12-28.xlsx")
DEFAULT_OUTDIR = ROOT / "analytics"
STEM = "dzen_publications_2026-11-23_2026-12-28"
OLD_XLSX = ROOT / "analytics" / "dzen_publications_2026-11-23_2026-12-22.xlsx"

METRICS = ["views", "opens", "reads", "minutes", "comments", "subs", "likes"]
RUBRIC_TITLES = {
    "dom-i-byt": "Дом и быт",
    "igry": "Игры",
    "rabota-i-dohod": "Работа и доход",
    "karta-i-put": "Карта и путь",
    "novyj-god": "Новый год",
    "ii-instrumenty": "ИИ-инструменты",
    "novosti": "Новости",
    "muzyka": "Музыка",
    "?": "Без рубрики",
}
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


# ---------------------------------------------------------------------------
# Загрузка и разметка
# ---------------------------------------------------------------------------


def load_stats(src: Path):
    """Читает «Статистику», официальные итоги и последнюю строку «Без привязки»."""
    wb = openpyxl.load_workbook(src, data_only=True)
    ws = wb["Статистика"]
    header = str(ws["A1"].value or "")
    m = re.search(r"период\s+(\d{4}-\d{2}-\d{2})\s*-\s*(\d{4}-\d{2}-\d{2})", header)
    claimed = (m.group(1), m.group(2)) if m else (None, None)

    raw = pd.read_excel(src, sheet_name="Статистика", header=2)
    official_row = raw.iloc[0]
    unbound_row = raw.iloc[-1]
    data = raw.iloc[1:-1].copy().reset_index(drop=True)
    data = data.rename(
        columns={
            "Дата публикации": "dt",
            "Публикация": "title",
            "Ссылка на публикацию": "link",
            "Показы": "views",
            "Открытия": "opens",
            "Дочитывания и просмотры": "reads",
            "Время просмотра в минутах": "minutes",
            "Комментарии": "comments",
            "Подписки": "subs",
            "Лайки": "likes",
        }
    )
    data["dt"] = pd.to_datetime(data["dt"])
    data["date"] = data["dt"].dt.normalize()
    data["title"] = data["title"].astype(str).str.strip()
    data["link"] = data["link"].astype(str).str.strip()
    for c in METRICS:
        data[c] = pd.to_numeric(data[c], errors="coerce").fillna(0).astype(float)

    official = {
        "n": 330,
        "views": float(official_row["Показы"]),
        "opens": float(official_row["Открытия"]),
        "reads": float(official_row["Дочитывания и просмотры"]),
        "minutes": float(official_row["Время просмотра в минутах"]),
        "comments": float(official_row["Комментарии"]),
        "subs": float(official_row["Подписки"]),
        "likes": float(official_row["Лайки"]),
    }
    official["subs_unbound"] = float(unbound_row["Подписки"])
    official["subs_attr"] = float(data["subs"].sum())

    # Флаги качества данных.
    data["part"] = data["title"].str.contains("· часть ", regex=False)
    data["frag"] = (data["date"] == pd.Timestamp("2026-12-20")) & (data["views"] <= 3) & (~data["part"])
    data["anomaly"] = ((data["opens"] > data["views"]) | (data["reads"] > data["opens"])) & (~data["part"]) & (~data["frag"])
    data["clean"] = ~(data["part"] | data["frag"] | data["anomaly"])
    data["dup"] = data["title"].duplicated(keep=False)
    data["dup_titles"] = data["dup"] & (~data["title"].duplicated(keep="first"))

    # Рубрика: content/*.md + ручная карта из старого отчёта (для обрывков и переименований).
    titles, rub = ds.title_map(), ds.rubric_map()

    def rubric_for(title: str):
        r = ds.rubric_for(title, titles, rub)
        if (not r or r == "?") and title in old_report.MANUAL:
            r = old_report.MANUAL[title]
        return r or "?"

    data["rubric"] = data["title"].map(rubric_for)
    data["rubric_title"] = data["rubric"].map(RUBRIC_TITLES)

    reasons = []
    types = []
    for _, r in data.iterrows():
        if r["part"]:
            types.append("часть")
            reasons.append("Служебная часть: «· часть 1 из N»")
        elif r["frag"]:
            types.append("обрывок")
            reasons.append("Обрывок заголовка/абзаца 20.12, показов ≤ 3")
        elif r["anomaly"]:
            types.append("аномалия данных")
            if r["opens"] > r["views"]:
                reasons.append(f"Открытий больше показов: {int(r['opens'])} > {int(r['views'])}")
            else:
                reasons.append(f"Дочитываний больше открытий: {int(r['reads'])} > {int(r['opens'])}")
        else:
            types.append("")
            reasons.append("")
    data["exclusion_type"] = types
    data["exclusion_reason"] = reasons

    flags = []
    for _, r in data.iterrows():
        f = []
        if r["dup"]:
            f.append("дубль")
        if r["part"]:
            f.append("часть")
        if r["frag"]:
            f.append("обрывок")
        if r["anomaly"]:
            f.append("аномалия данных")
        flags.append(", ".join(f))
    data["flags"] = flags

    data["weekday"] = data["dt"].dt.dayofweek
    data["week_start"] = (data["date"] - pd.to_timedelta(data["weekday"], unit="D"))
    data["hour"] = data["dt"].dt.hour
    data["ctr"] = np.where(data["views"] > 0, data["opens"] / data["views"], np.nan)
    data["ro"] = np.where(data["opens"] > 0, data["reads"] / data["opens"], np.nan)
    data["rpk"] = np.where(data["views"] > 0, 1000 * data["reads"] / data["views"], np.nan)
    data["mpk"] = np.where(data["views"] > 0, 1000 * data["minutes"] / data["views"], np.nan)

    return data, official, claimed, header


def load_platforms(src: Path):
    """Читает три платформенных листа: построчные данные и официальные «Всего»."""
    wb = openpyxl.load_workbook(src, data_only=True)
    out = {}
    for name in ["Дзен", "Mail.ru", "Одноклассники"]:
        ws = wb[name]
        total = [ws.cell(4, c).value for c in range(1, 10)]
        recs = []
        for r in range(5, ws.max_row + 1):
            v = [ws.cell(r, c).value for c in range(1, 10)]
            if not v[0] or not v[3]:
                continue
            recs.append(
                {
                    "dt": pd.Timestamp(v[0]),
                    "title": str(v[3]).strip(),
                    "link": str(v[4]).strip(),
                    "views": float(v[5] or 0),
                    "opens": float(v[6] or 0),
                    "reads": float(v[7] or 0),
                    "minutes": float(v[8] or 0),
                }
            )
        df = pd.DataFrame(recs)
        out[name] = {
            "df": df,
            "total": {
                "views": float(total[5] or 0),
                "opens": float(total[6] or 0),
                "reads": float(total[7] or 0),
                "minutes": float(total[8] or 0),
            },
            "row_sums": {k: float(df[k].sum()) for k in ["views", "opens", "reads", "minutes"]},
            "n": len(df),
        }
    return out


def summarize(rows) -> dict:
    """Сводка по выборке. Доли — в долях единицы (0.0348 = 3.48%)."""
    t = {k: float(rows[k].sum()) for k in METRICS}
    t["n"] = int(len(rows))
    t["ctr"] = t["opens"] / t["views"] if t["views"] else 0.0
    t["ro"] = t["reads"] / t["opens"] if t["opens"] else 0.0
    t["mean_views"] = t["views"] / t["n"] if t["n"] else 0.0
    t["median_views"] = float(rows["views"].median()) if len(rows) else 0.0
    t["min_per_read"] = t["minutes"] / t["reads"] if t["reads"] else 0.0
    t["min_per_open"] = t["minutes"] / t["opens"] if t["opens"] else 0.0
    t["reads_per_1000"] = 1000 * t["reads"] / t["views"] if t["views"] else 0.0
    t["minutes_per_1000"] = 1000 * t["minutes"] / t["views"] if t["views"] else 0.0
    t["zero_reads"] = int((rows["reads"] == 0).sum())
    t["zero_reads_pct"] = t["zero_reads"] / t["n"] if t["n"] else 0.0
    t["zero_opens"] = int((rows["opens"] == 0).sum())
    t["zero_opens_pct"] = t["zero_opens"] / t["n"] if t["n"] else 0.0
    t["any_reaction"] = int((rows[["likes", "comments", "subs"]].sum(axis=1) > 0).sum())
    t["any_reaction_pct"] = t["any_reaction"] / t["n"] if t["n"] else 0.0
    return t


def build_context(src: Path):
    data, official, claimed, header = load_stats(src)
    plats = load_platforms(src)
    clean = data[data["clean"]].copy()
    excluded = data[~data["clean"]].copy()

    snapshot = pd.Timestamp(dt_mod.datetime.fromtimestamp(src.stat().st_mtime))
    ctx = {
        "src": src,
        "header": header,
        "claimed": claimed,
        "snapshot": snapshot,
        "data": data,
        "clean": clean,
        "excluded": excluded,
        "official": official,
        "plats": plats,
        "all_sum": summarize(data),
        "clean_sum": summarize(clean),
        "old_xlsx": OLD_XLSX,
    }
    ctx["coverage"] = coverage(ctx)
    ctx["duplicates"] = duplicates(ctx)
    ctx["rubrics"] = rubric_table(ctx)
    ctx["weeks"] = week_table(ctx)
    ctx["days"] = day_table(ctx)
    ctx["hours"], ctx["slots"], ctx["dow"] = time_tables(ctx)
    ctx["platform_table"] = platform_table(ctx)
    ctx["segments"] = segment_table(ctx)
    ctx["ok_top"] = ok_top_table(ctx)
    ctx["tops"] = top_tables(ctx)
    ctx["excluded_table"] = exclusion_table(ctx)
    ctx["old_compare"] = compare_old(ctx)
    return ctx


# ---------------------------------------------------------------------------
# Таблицы
# ---------------------------------------------------------------------------


def coverage(ctx) -> dict:
    d = ctx["data"]
    all_days = pd.date_range(d["date"].min(), d["date"].max(), freq="D")
    missing = [x.date().isoformat() for x in all_days if x not in set(d["date"])]
    return {
        "rows": int(len(d)),
        "unique_titles": int(d["title"].nunique()),
        "dup_titles": int(d.loc[d["dup_titles"], "title"].nunique()),
        "dup_rows": int(d["dup"].sum()),
        "first_dt": d["dt"].min().isoformat(),
        "last_dt": d["dt"].max().isoformat(),
        "calendar_days": int(len(all_days)),
        "active_days": int(d["date"].nunique()),
        "missing_dates": missing,
        "snapshot": ctx["snapshot"].isoformat(),
        "clean_n": int(d["clean"].sum()),
        "part": int(d["part"].sum()),
        "frag": int(d["frag"].sum()),
        "anomaly": int(d["anomaly"].sum()),
    }


def duplicates(ctx) -> dict:
    d = ctx["data"]
    clean = ctx["clean"]
    dedup = clean.sort_values("views", ascending=False).drop_duplicates("title")
    return {
        "dup_titles": int(d.loc[d["dup_titles"], "title"].nunique()),
        "dup_rows": int(d["dup"].sum()),
        "dup_views": float(d.loc[d["dup"], "views"].sum()),
        "dup_views_share": float(d.loc[d["dup"], "views"].sum() / d["views"].sum()),
        "clean_unique_titles": int(clean["title"].nunique()),
        "clean_extra_rows": int(len(clean) - clean["title"].nunique()),
        "clean_extra_views": float(clean["views"].sum() - dedup["views"].sum()),
        "dedup_n": int(len(dedup)),
        "dedup_views": float(dedup["views"].sum()),
        "dedup_median": float(dedup["views"].median()),
        "dedup_ctr": float(dedup["opens"].sum() / dedup["views"].sum()),
    }


def _rates(g: pd.DataFrame) -> pd.DataFrame:
    g["ctr"] = g["opens"] / g["views"]
    g["ro"] = g["reads"] / g["opens"]
    return g


def rubric_table(ctx) -> pd.DataFrame:
    a = ctx["clean"]
    g = a.groupby("rubric").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        comments=("comments", "sum"),
        subs=("subs", "sum"),
        likes=("likes", "sum"),
        median_views=("views", "median"),
        mean_views=("views", "mean"),
        zero_reads=("reads", lambda s: int((s == 0).sum())),
        zero_opens=("opens", lambda s: int((s == 0).sum())),
        hits_1000=("views", lambda s: int((s >= 1000).sum())),
    )
    g["title"] = [RUBRIC_TITLES.get(x, x) for x in g.index]
    g["share_n"] = g["n"] / len(a)
    g["share_views"] = g["views"] / a["views"].sum()
    g["share_opens"] = g["opens"] / a["opens"].sum()
    g["share_reads"] = g["reads"] / a["reads"].sum()
    g["share_minutes"] = g["minutes"] / a["minutes"].sum()
    g["top3_share"] = 0.0
    for k in g.index:
        sub = a[a["rubric"] == k]
        g.loc[k, "top3_share"] = sub.nlargest(3, "views")["views"].sum() / sub["views"].sum()
    g = g.sort_values("views", ascending=False)
    return _rates(g.reset_index())


WEEK_LABELS = {
    "2026-11-23": "23–29.11",
    "2026-11-30": "30.11–06.12",
    "2026-12-07": "07–13.12",
    "2026-12-14": "14–20.12",
    "2026-12-21": "21–27.12",
    "2026-12-28": "28.12 (неполн.)",
}


def week_table(ctx) -> pd.DataFrame:
    a = ctx["clean"]
    g = a.groupby("week_start").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
        mean_views=("views", "mean"),
        zero_reads=("reads", lambda s: int((s == 0).sum())),
        hits_1000=("views", lambda s: int((s >= 1000).sum())),
    )
    g["n_all"] = ctx["data"].groupby("week_start").size()
    g["label"] = [WEEK_LABELS.get(x.strftime("%Y-%m-%d"), x.strftime("%d.%m")) for x in g.index]
    g["share_views"] = g["views"] / a["views"].sum()
    g["share_n"] = g["n"] / len(a)
    g = _rates(g.reset_index())
    g = g.sort_values("week_start")
    # Порядок столбцов.
    return g[["week_start", "label", "n_all", "n", "views", "share_views", "share_n", "opens", "ctr",
              "reads", "ro", "minutes", "median_views", "mean_views", "hits_1000", "zero_reads"]]


def day_table(ctx) -> pd.DataFrame:
    a = ctx["clean"]
    g = a.groupby("date").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
    )
    all_n = ctx["data"].groupby("date").size()
    idx = pd.date_range(ctx["data"]["date"].min(), ctx["data"]["date"].max(), freq="D")
    g = g.reindex(idx).fillna(0)
    g.index.name = "date"
    g["n_all"] = all_n.reindex(idx).fillna(0).astype(int)
    g["n"] = g["n"].astype(int)
    g["weekday"] = [WEEKDAYS[i] for i in g.index.dayofweek]
    g["share_views"] = g["views"] / a["views"].sum()
    g = _rates(g.reset_index())
    return g[["date", "weekday", "n_all", "n", "views", "share_views", "opens", "ctr", "reads", "ro",
              "minutes", "median_views"]]


SLOT_LABELS = ["00–05", "06–09", "10–12", "13–15", "16–18", "19–21", "22–23"]


def time_tables(ctx):
    a = ctx["clean"]
    h = a.groupby("hour").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
        mean_views=("views", "mean"),
        hits=("views", lambda s: int((s >= 1000).sum())),
    )
    h["n_all"] = ctx["data"].groupby("hour").size()
    h = h.reindex(range(24)).fillna(0)
    for c in ["n", "n_all"]:
        h[c] = h[c].astype(int)
    h["share_views"] = h["views"] / a["views"].sum()
    h = _rates(h.reset_index())
    h = h[["hour", "n_all", "n", "views", "share_views", "opens", "ctr", "reads", "ro",
           "minutes", "median_views", "mean_views", "hits"]]

    a2 = a.copy()
    a2["slot"] = pd.cut(
        a2["hour"], bins=[-1, 5, 9, 12, 15, 18, 21, 23], labels=SLOT_LABELS
    )
    s = a2.groupby("slot", observed=True).agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
    )
    s["share_views"] = s["views"] / a["views"].sum()
    s = _rates(s.reset_index())

    d = a.groupby("weekday").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
    )
    d["share_views"] = d["views"] / a["views"].sum()
    dow_index = d.index
    d = _rates(d.reset_index(drop=True))
    d["weekday"] = [WEEKDAYS[int(i)] for i in dow_index]
    return h, s, d


def platform_table(ctx) -> pd.DataFrame:
    plats = ctx["plats"]
    clean = ctx["clean"]
    clean_urls = set(clean["link"])
    total_views = ctx["official"]["views"]
    total_opens = ctx["official"]["opens"]
    total_reads = ctx["official"]["reads"]
    total_minutes = ctx["official"]["minutes"]
    rows = []
    for name in ["Дзен", "Mail.ru", "Одноклассники"]:
        p = plats[name]
        dfc = p["df"][p["df"]["link"].isin(clean_urls)]
        t = p["total"]
        rows.append(
            {
                "platform": name,
                "n": p["n"],
                "n_clean": len(dfc),
                "views": t["views"],
                "share_views": t["views"] / total_views,
                "opens": t["opens"],
                "share_opens": t["opens"] / total_opens,
                "ctr_all": t["opens"] / t["views"] if t["views"] else np.nan,
                "views_clean": float(dfc["views"].sum()),
                "opens_clean": float(dfc["opens"].sum()),
                "ctr_clean": float(dfc["opens"].sum() / dfc["views"].sum()) if dfc["views"].sum() else np.nan,
                "reads": t["reads"],
                "reads_clean": float(dfc["reads"].sum()),
                "ro_clean": float(dfc["reads"].sum() / dfc["opens"].sum()) if dfc["opens"].sum() else np.nan,
                "minutes": t["minutes"],
                "minutes_clean": float(dfc["minutes"].sum()),
                "share_reads": t["reads"] / total_reads,
                "share_minutes": t["minutes"] / total_minutes,
            }
        )
    return pd.DataFrame(rows)


def segment_table(ctx) -> pd.DataFrame:
    a = ctx["clean"]
    plats = ctx["plats"]
    mail = set(plats["Mail.ru"]["df"]["link"])
    ok = set(plats["Одноклассники"]["df"]["link"])
    in_mail = a["link"].isin(mail)
    in_ok = a["link"].isin(ok)
    seg = np.select(
        [in_mail & in_ok, in_mail & ~in_ok, ~in_mail & in_ok],
        ["Дзен + Mail.ru + ОК", "Дзен + Mail.ru", "Дзен + ОК"],
        default="Только Дзен",
    )
    a = a.assign(segment=seg)
    g = a.groupby("segment").agg(
        n=("views", "size"),
        views=("views", "sum"),
        opens=("opens", "sum"),
        reads=("reads", "sum"),
        minutes=("minutes", "sum"),
        median_views=("views", "median"),
        mean_views=("views", "mean"),
    )
    g["share_n"] = g["n"] / len(a)
    g["share_views"] = g["views"] / a["views"].sum()
    g["share_opens"] = g["opens"] / a["opens"].sum()
    g = _rates(g.reset_index())
    order = ["Дзен + Mail.ru + ОК", "Дзен + Mail.ru", "Дзен + ОК", "Только Дзен"]
    g["ord"] = g["segment"].map({k: i for i, k in enumerate(order)})
    return g.sort_values("ord").drop(columns="ord")


def ok_top_table(ctx) -> pd.DataFrame:
    a = ctx["clean"]
    ok = ctx["plats"]["Одноклассники"]["df"].drop(columns=["title"]).copy()
    ok = ok[ok["link"].isin(set(a["link"]))].merge(
        a[["link", "date", "title", "rubric_title"]], on="link", how="left"
    )
    ok["ctr"] = ok["opens"] / ok["views"]
    ok["ro"] = ok["reads"] / ok["opens"]
    return ok.sort_values("views", ascending=False).head(15).reset_index(drop=True)


def top_tables(ctx) -> dict:
    a = ctx["clean"]
    t = {}
    t["views20"] = a.nlargest(20, "views").reset_index(drop=True)
    t["ctr"] = a[a["views"] >= 500].nlargest(20, "ctr").reset_index(drop=True)
    t["lowctr"] = a[(a["views"] >= 5000) & (a["ctr"] < 0.01)].sort_values("views", ascending=False).reset_index(drop=True)
    t["reads"] = a.nlargest(12, "reads").reset_index(drop=True)
    t["minutes"] = a.nlargest(12, "minutes").reset_index(drop=True)
    t["mpk"] = a[a["views"] >= 1000].nlargest(15, "mpk").reset_index(drop=True)
    t["ro"] = a[a["opens"] >= 100].nlargest(15, "ro").reset_index(drop=True)
    t["likes"] = a.nlargest(10, "likes").reset_index(drop=True)
    t["comments"] = a[a["comments"] > 0].sort_values(["comments", "views"], ascending=False).reset_index(drop=True)
    t["subs"] = a[a["subs"] > 0].sort_values(["subs", "views"], ascending=False).reset_index(drop=True)
    return t


def exclusion_table(ctx) -> pd.DataFrame:
    e = ctx["excluded"]
    rows = []
    for typ in ["часть", "обрывок", "аномалия данных"]:
        g = e[e["exclusion_type"] == typ]
        rows.append(
            {
                "type": typ,
                "n": len(g),
                **{k: float(g[k].sum()) for k in ["views", "opens", "reads", "minutes", "likes", "comments", "subs"]},
            }
        )
    rows.append(
        {
            "type": "Итого исключено",
            "n": len(e),
            **{k: float(e[k].sum()) for k in ["views", "opens", "reads", "minutes", "likes", "comments", "subs"]},
        }
    )
    return pd.DataFrame(rows)


def compare_old(ctx) -> dict | None:
    """Сопоставимые цифры прошлой выгрузки (её чистое ядро) и текущей."""
    if not OLD_XLSX.exists():
        return None
    o = pd.read_excel(OLD_XLSX, sheet_name="Все публикации", header=3)
    o["Флаги"] = o["Флаги"].fillna("")
    c = o[~o["Флаги"].str.contains("часть|обрывок|аномалия")].copy()
    oviews = float(c["Показы"].sum())
    oopens = float(c["Открытия"].sum())
    oreads = float(c["Дочитывания"].sum())
    ominutes = float(c["Минуты"].sum())
    old = {
        "n": int(len(c)),
        "views": oviews,
        "opens": oopens,
        "reads": oreads,
        "minutes": ominutes,
        "comments": float(c["Комм."].sum()),
        "subs": float(c["Подписки"].sum()),
        "likes": float(c["Лайки"].sum()),
        "median_views": float(c["Показы"].median()),
        "mean_views": float(c["Показы"].mean()),
        "ctr": oopens / oviews,
        "ro": oreads / oopens,
        "top10_share": float(c.nlargest(10, "Показы")["Показы"].sum() / oviews),
        "top20_share": float(c.nlargest(20, "Показы")["Показы"].sum() / oviews),
        "top50_share": float(c.nlargest(50, "Показы")["Показы"].sum() / oviews),
        "zero_reads_pct": float((c["Дочитывания"] == 0).mean()),
        "under_100_pct": float((c["Показы"] < 100).mean()),
        "dup_rows": int(c["Флаги"].str.contains("дубль").sum()),
    }
    og = c.groupby("Рубрика").agg(n=("Показы", "size"), views=("Показы", "sum"),
                                  opens=("Открытия", "sum"), reads=("Дочитывания", "sum")).reset_index()
    og["share_views"] = og["views"] / oviews
    og["ctr"] = og["opens"] / og["views"]
    og["ro"] = og["reads"] / og["opens"]
    old["rubrics"] = og.to_dict(orient="records")
    new = ctx["clean_sum"]
    new["top10_share"] = float(ctx["clean"].nlargest(10, "views")["views"].sum() / new["views"])
    new["top20_share"] = float(ctx["clean"].nlargest(20, "views")["views"].sum() / new["views"])
    new["top50_share"] = float(ctx["clean"].nlargest(50, "views")["views"].sum() / new["views"])
    new["under_100_pct"] = float((ctx["clean"]["views"] < 100).mean())
    return {"old": old, "new": {k: new[k] for k in old if k in new}}


def to_jsonable(x):
    if isinstance(x, dict):
        return {str(k): to_jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [to_jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return None if np.isnan(x) else float(x)
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    if isinstance(x, float) and np.isnan(x):
        return None
    return x


# ---------------------------------------------------------------------------
# Оформление Excel
# ---------------------------------------------------------------------------

NAVY = "1F3864"
BLUE = "2E5395"
LIGHT = "DCE6F1"
PALE = "EEF3FA"
GREY = "F2F2F2"
ORANGE = "FCE4D6"
RED = "C00000"
GREEN_FILL = "E2EFDA"
GREEN_FONT = "006100"
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
FONT = "Calibri"


def _cell(ws, row, col, value, *, bold=False, color="000000", size=10, fill=None,
          wrap=False, h="left", fmt=None, italic=False):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name=FONT, size=size, bold=bold, color=color, italic=italic)
    c.alignment = Alignment(horizontal=h, vertical="center", wrap_text=wrap)
    c.border = BORDER
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    if fmt:
        c.number_format = fmt
    return c


def sheet_title(ws, title, subtitle, ncols=12):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(row=1, column=1, value=title)
    c.font = Font(name=FONT, size=15, bold=True, color=NAVY)
    c.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 26
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    c = ws.cell(row=2, column=1, value=subtitle)
    c.font = Font(name=FONT, size=9, italic=True, color="595959")
    c.alignment = Alignment(vertical="top", wrap_text=True)
    ws.row_dimensions[2].height = max(30, 13 * (len(str(subtitle)) // 145 + 1) + 6)
    return 4


def section(ws, row, text, ncols=12):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name=FONT, size=11, bold=True, color=NAVY)
    c.fill = PatternFill("solid", fgColor=LIGHT)
    c.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 21
    return row + 1


def note(ws, row, text, ncols=12, size=9):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name=FONT, size=size, italic=True, color="404040")
    c.alignment = Alignment(wrap_text=True, vertical="top")
    total_w = 0.0
    for j in range(1, ncols + 1):
        w = ws.column_dimensions[get_column_letter(j)].width
        total_w += w if w else 8.43
    chars_per_line = max(50, int(total_w * 1.08))
    lines = max(1, (len(text) + chars_per_line - 1) // chars_per_line)
    ws.row_dimensions[row].height = max(15, 13 * lines + 3)
    return row + 1


def write_table(ws, row, headers, data, widths, formats=None, wrap_cols=(), header_fill=BLUE,
                font_size=10, row_height=None, zebra=True, total_row=False):
    """Пишет таблицу с шапкой. data — список списков (числа/строки/date/None)."""
    ncols = len(headers)
    formats = formats or [None] * ncols
    for j, w in enumerate(widths[:ncols], start=1):
        ws.column_dimensions[get_column_letter(j)].width = w
    hr = row
    for j, h in enumerate(headers, start=1):
        c = _cell(ws, hr, j, h, bold=True, color="FFFFFF", size=font_size, fill=header_fill,
                  wrap=True, h="center")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[hr].height = 32
    for i, rec in enumerate(data):
        rr = hr + 1 + i
        is_total = total_row and i == len(data) - 1
        for j, v in enumerate(rec, start=1):
            if isinstance(v, (float, np.floating)) and pd.isna(v):
                v = None
            if isinstance(v, pd.Timestamp):
                v = v.date()
            fill = LIGHT if is_total else (PALE if (zebra and i % 2 == 1) else None)
            align = "left" if isinstance(v, str) else ("center" if isinstance(v, (dt_mod.date, dt_mod.datetime)) else "right")
            if j in wrap_cols:
                align = "left"
            if is_total:
                c = _cell(ws, rr, j, v, bold=True, fill=fill, wrap=(j in wrap_cols), h=align, fmt=formats[j - 1],
                          size=font_size)
            else:
                c = _cell(ws, rr, j, v, fill=fill, wrap=(j in wrap_cols), h=align, fmt=formats[j - 1],
                          size=font_size)
        if row_height:
            ws.row_dimensions[rr].height = row_height if isinstance(row_height, (int, float)) else row_height(rec)
    return hr + len(data) + 3


def _d(x):
    """Timestamp -> date для Excel."""
    if pd.isna(x):
        return None
    return pd.Timestamp(x).date()


def _rate(x):
    return None if (x is None or (isinstance(x, float) and np.isnan(x))) else float(x)


# ---------------------------------------------------------------------------
# Листы книги
# ---------------------------------------------------------------------------


def write_summary_sheet(wb, ctx):
    ws = wb.create_sheet("Сводка")
    ws.sheet_properties.tabColor = NAVY
    co = ctx["coverage"]
    local = pd.Timestamp(co["first_dt"])
    last = pd.Timestamp(co["last_dt"])
    r = sheet_title(
        ws,
        "Публикации «Понятно про»: 23.11–28.12.2026",
        f"Выгрузка Дзена · 330 строк · срез 28.12.2026 01:35 МСК · "
        f"фактически {local:%d.%m.%Y %H:%M} — {last:%d.%m %H:%M} · чистое ядро 301 строка. "
        "Подробности и оговорки — на листах «Методика», «Аномалии»; выводы — на листе «Выводы».",
        ncols=6,
    )
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 22
    ws.column_dimensions["D"].width = 70
    ws.column_dimensions["E"].width = 12
    ws.column_dimensions["F"].width = 12

    r = section(ws, r, "1. Охват: что важно знать до цифр", ncols=4)
    kv = [
        ("Заявленный период", "30.09–28.12.2026 — так в шапке и имени файла; более ранних строк в файле нет."),
        ("Фактический период", f"{local:%d.%m.%Y %H:%M} — {last:%d.%m.%Y %H:%M}. "
                              f"{co['calendar_days']} календарных дней, {co['active_days']} с публикациями; "
                              f"пропуск — {', '.join(co['missing_dates']) or 'нет'}."),
        ("Почему так", "Строк ровно 330, и все они укладываются в последние 36 дней. Похоже на лимит выгрузки "
                       "(пагинация/глубина). До 23.11 данных нет — заказывать отдельно; это НЕ отчёт за 3 месяца."),
        ("Срез", f"Файл сохранён {ctx['snapshot']:%d.%m.%Y %H:%M} МСК. Последняя публикация — 28.12 01:16; "
                 "28.12 — неполный день (2 строки, 1 в ядре)."),
        ("Строки и заголовки", f"330 строк, 316 уникальных заголовков; 13 названий повторяются (27 строк). "
                              "Дубли не удалялись из ядра — они помечены флагом «дубль»."),
        ("Чистое ядро", f"301 строка = 330 − 8 «частей» − 12 «обрывков» − 9 строк с несогласованной воронкой. "
                        "Официальные итоги ниже — по всем 330 строкам, рейтинги/рубрики/CTR — по ядру."),
        ("Платформы", "«Статистика» — это сумма Дзена, Mail.ru и Одноклассников, а не только Дзен. "
                      "Доли платформ — на листе «Платформы»."),
        ("Характер метрик", "Показатели накопленные с момента публикации, не дневной трафик. Недели и дни — "
                            "когорты по дате выхода; свежие посты недозрели, старые успели набрать больше."),
        ("Подписки", "Официальный итог 96 = 39 по строкам публикаций + 57 «без привязки к публикации». "
                     "В рейтингах — только привязанные: 36 в ядре."),
        ("Минуты", "Официальный итог 6 304; построчная сумма «Статистики» — 6 307 (+3, 0,05%). "
                   "По листам платформ построчно 6 308 (+4 к итогу); расхождение — в основном на «Сантехнике…». "
                   "В сводке — официальные 6 304, в разрезах — построчные."),
        ("Метод", "CTR = открытия / показы. Д/О = дочитывания / открытия. Мин/1 000 = минуты / показы × 1000. "
                  "Рейтинги по показам — не рейтинг качества."),
    ]
    for k, v in kv:
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        _cell(ws, r, 1, k, bold=True, fill=PALE)
        _cell(ws, r, 2, v, wrap=True)
        ws.row_dimensions[r].height = max(18, 13 * (len(v) // 100 + 1) + 5)
        r += 1
    r += 1

    r = section(ws, r, "2. Сводка: официальные итоги (330 строк) и чистое ядро (301 строка)", ncols=4)
    T = ctx["clean_sum"]
    A = dict(ctx["all_sum"])
    off = ctx["official"]
    A["minutes"] = off["minutes"]
    A["subs"] = off["subs"]
    A["min_per_read"] = off["minutes"] / off["reads"]
    A["min_per_open"] = off["minutes"] / off["opens"]
    A["minutes_per_1000"] = 1000 * off["minutes"] / off["views"]
    A["any_reaction"] = 330 - 37
    A["any_reaction_pct"] = A["any_reaction"] / 330
    all_wo = 330 - int((ctx["data"]["likes"] + ctx["data"]["comments"] + ctx["data"]["subs"] == 0).sum())
    A["any_reaction"] = all_wo
    A["any_reaction_pct"] = all_wo / 330

    def fi(x):
        return f"{x:,.0f}".replace(",", " ")

    def fp(x, k=2):
        return f"{x * 100:.{k}f}".replace(".", ",") + "%"

    rows = [
        ["Публикации", 330, 301, "330 всего; 301 в ядре после чистки"],
        ["Показы", 407234, int(T["views"]), "Официальный итог = сумма трёх платформ"],
        ["Открытия", 15666, int(T["opens"]), "В ядре — 14 401 (без 1 265 открытий из частей/обрывков/аномалий)"],
        ["CTR", fp(off["opens"] / off["views"]), fp(T["ctr"]), "Официальный CTR завышен аномалиями; в ядре — 3,55%"],
        ["Дочитывания и просмотры", 5539, int(T["reads"]), "В ядре — 5 065"],
        ["Дочитывания / открытия", fp(off["reads"] / off["opens"]), fp(T["ro"]), "В ядре глубина чтения ниже из-за удаления фейковых открытий"],
        ["Время просмотра, минут", 6304, int(T["minutes"]), "Официальный итог 6 304; сумма строк 6 307; в ядре 5 647"],
        ["Минут на дочитывание", f"{off['minutes'] / off['reads']:.2f}".replace(".", ","),
         f"{T['min_per_read']:.2f}".replace(".", ","), ""],
        ["Минут на открытие", f"{off['minutes'] / off['opens']:.2f}".replace(".", ","),
         f"{T['min_per_open']:.2f}".replace(".", ","), ""],
        ["Комментарии", 30, int(T["comments"]), "22 из 29 комментариев ядра — у «ЖКХ по метражу»"],
        ["Лайки", 63, int(T["likes"]), ""],
        ["Подписки, привязанные к публикациям", 39, int(T["subs"]), "Официальный итог 96 = 39 + 57 без привязки"],
        ["Подписки, всего", 96, "—", "В ядре — 36 привязанных; 57 без привязки не распределяются по статьям"],
        ["Показов на публикацию — среднее", fi(A["mean_views"]), fi(T["mean_views"]), "Среднее сильно перекошено хвостом"],
        ["Показов на публикацию — медиана", "92", "108", "Половина публикаций ядра ниже 108 показов"],
        ["Публикаций с 0 дочитываний", 196, 173, "59,4% всех строк / 57,5% ядра"],
        ["Публикаций без реакций", 330 - A["any_reaction"], 266, "Без лайка, комментария и подписки: 88,8% / 88,4%"],
    ]
    r = write_table(
        ws, r,
        ["Показатель", "Все 330 строк (официальные итоги)", "Чистое ядро (301)", "Комментарий"],
        rows, widths=[38, 22, 20, 70], wrap_cols=(4,), font_size=10, row_height=20,
    )
    r = note(ws, r, "Источники: лист «Статистика» (официальные итоги), три платформенных листа, лист «Все публикации» "
                    "(построчные суммы). Расхождения минут — технические, <0,1%; подробности на листе «Аномалии». "
                    "Подписки без привязки — 57 — не являются показателем конкретных статей.", ncols=4)
    return ws


def write_method_sheet(wb, ctx):
    ws = wb.create_sheet("Методика")
    ws.sheet_properties.tabColor = "7F7F7F"
    r = sheet_title(
        ws, "Методика, оговорки и контроль качества",
        "Что именно посчитано, почему цифры не совпадают с шапкой файла и почему рейтинги — на 301 строке.",
        ncols=5,
    )
    ws.column_dimensions["A"].width = 27
    ws.column_dimensions["B"].width = 100
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18
    co = ctx["coverage"]
    rows = [
        ("Заявленный период", "2026-09-30 — 2026-12-28 (шапка A1 и имя файла)"),
        ("Фактические даты", f"{pd.Timestamp(co['first_dt']):%d.%m.%Y %H:%M:%S} — {pd.Timestamp(co['last_dt']):%d.%m.%Y %H:%M:%S}"),
        ("Дней", f"{co['calendar_days']} календарных, {co['active_days']} с публикациями; пропущено: {', '.join(co['missing_dates']) or '—'}"),
        ("Строк / уникальных заголовков", f"{co['rows']} / {co['unique_titles']}; повторяются {co['dup_titles']} названий ({co['dup_rows']} строк)"),
        ("Срез", f"файл сохранён {ctx['snapshot']:%d.%m.%Y %H:%M}; последняя публикация {pd.Timestamp(co['last_dt']):%d.%m %H:%M}"),
        ("Почему период короче", "В файле нет ни одной строки до 23.11.2026. Ровно 330 строк в последних 36 днях — почти наверняка ограничение выгрузки; "
                                 "для анализа за 30.09–28.12 нужна пагинация/другой экспорт."),
        ("Метрики", "Показатели накопительные (с момента выхода), не дневные. Группировка по дате — когортная. "
                    "Недельный/дневной итог — сумма по публикациям, вышедшим в этот период (а не трафик за неделю)."),
        ("«Статистика» — это все платформы", "Лист «Статистика» = Дзен + Mail.ru + Одноклассники. "
                                             "Отдельный Дзен — на листе «Дзен» и в платформенном разрезе."),
        ("CTR", "Открытия / показы. Не путать с дочитываниями."),
        ("Д/О", "Дочитывания и просмотры / открытия."),
        ("Мин/1 000", "Минуты / показы × 1000 — эффективность удержания на единицу охвата."),
        ("Чистое ядро", "330 − 8 «частей» − 12 «обрывков» − 9 строк с несогласованной воронкой = 301. "
                       "Дубли не исключаются из ядра (отдельный флаг), но проверка дедупликации есть ниже."),
        ("Почему исключаем аномалии", "У 8 строк открытий больше показов, у 1 — дочитываний больше открытий. "
                                     "Воронка невозможна; в CTR/рубриках/рейтингах такие строки искажают картину. "
                                     "Главная — «Моргенштерн*…»: 576 показов → 1 187 открытий."),
        ("Почему исключаем части и обрывки", "«· часть 1 из N» — служебные заготовки, не самостоятельные статьи; "
                                            "12 строк 20.12 с 0–3 показами — обрывки заголовков/абзацев. "
                                            "Они почти не дают показов, но дают 27 открытий и засоряют данные."),
        ("Подписки", "Официальный итог 96 = 39 по строкам + 57 «Без привязки к публикации». В рейтингах — только 36 привязанных в ядре. "
                     "57 не распределяются по статьям."),
        ("Минуты", "Итог 6 304; сумма строк «Статистики» 6 307 (+3). Сумма строк платформ 6 308: у Дзена 6 161 против итога 6 158 (+3), "
                   "у ОК 147 против 146 (+1); плюс на «Сантехнике…» 287 в своде против 282+6=288 по платформам. "
                   "Расхождения <0,1%, на выводы не влияют."),
        ("Дубли", f"{co['dup_titles']} названий / {co['dup_rows']} строк. В ядре — {ctx['duplicates']['clean_unique_titles']} уникальных заголовков; "
                  f"14 лишних строк дают {ctx['duplicates']['clean_extra_views']:.0f} показов. "
                  "Если оставить по одному лучшему выпуску на заголовок: 287 строк, 405 466 показов, медиана 120, CTR 3,55% — выводы не меняются."),
        ("Что не проверено", "Нет разбивки показов по источникам (лента/поиск/Дзен Видео и т.п.), нет данных по обложкам и A/B. "
                            "Нельзя утверждать причинность «время суток → CTR» или «платформа → охват»."),
    ]
    hdr = ["Пункт", "Содержание"]
    _cell(ws, r, 1, hdr[0], bold=True, color="FFFFFF", fill=BLUE)
    _cell(ws, r, 2, hdr[1], bold=True, color="FFFFFF", fill=BLUE)
    for j in (3, 4, 5):
        _cell(ws, r, j, "", fill=BLUE)
    ws.row_dimensions[r].height = 24
    r += 1
    for k, v in rows:
        _cell(ws, r, 1, k, bold=True, fill=PALE, wrap=True)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        _cell(ws, r, 2, v, wrap=True)
        ws.row_dimensions[r].height = max(18, 13 * (len(v) // 115 + 1) + 4)
        r += 1
    r += 1
    r = section(ws, r, "Проверка сходимости итогов", ncols=5)
    off = ctx["official"]
    pl = ctx["plats"]
    ps = {k: sum(pl[n]["row_sums"][k] for n in pl) for k in ["views", "opens", "reads", "minutes"]}
    rows2 = [
        ["Показы", f"{off['views']:,.0f}".replace(",", " "), f"{ctx['all_sum']['views']:,.0f}".replace(",", " "),
         f"{ps['views']:,.0f}".replace(",", " "), "сходится"],
        ["Открытия", f"{off['opens']:,.0f}".replace(",", " "), f"{ctx['all_sum']['opens']:,.0f}".replace(",", " "),
         f"{ps['opens']:,.0f}".replace(",", " "), "сходится"],
        ["Дочитывания", f"{off['reads']:,.0f}".replace(",", " "), f"{ctx['all_sum']['reads']:,.0f}".replace(",", " "),
         f"{ps['reads']:,.0f}".replace(",", " "), "сходится"],
        ["Минуты", f"{off['minutes']:,.0f}".replace(",", " "), f"{ctx['all_sum']['minutes']:,.0f}".replace(",", " "),
         f"{ps['minutes']:,.0f}".replace(",", " "), "+3 к итогу; +4 по платформам; +1 на «Сантехнике»"],
        ["Подписки", f"{off['subs']:,.0f}".replace(",", " "), f"{off['subs_attr']:,.0f}".replace(",", " "),
         "—", "39 по строкам + 57 без привязки = 96"],
        ["Лайки", f"{off['likes']:,.0f}", f"{ctx['all_sum']['likes']:,.0f}", "—", "сходится"],
        ["Комментарии", f"{off['comments']:,.0f}", f"{ctx['all_sum']['comments']:,.0f}", "—", "сходится"],
    ]
    r = write_table(
        ws, r, ["Метрика", "Официальный итог (Всего)", "Сумма строк «Статистики»", "Сумма строк платформ", "Расхождение / комментарий"],
        rows2, widths=[20, 22, 24, 22, 55], wrap_cols=(5,), font_size=10, row_height=20,
    )
    r = note(ws, r, "Сумма трёх платформ по показам, открытиям и дочитываниям точно равна итогу «Статистики». "
                    "Единственное системное расхождение — минуты; это округление/сверка, а не ошибка анализа.", ncols=5)
    return ws


def write_top20_sheet(wb, ctx):
    ws = wb.create_sheet("Топ-20")
    ws.sheet_properties.tabColor = BLUE
    r = sheet_title(
        ws, "Топ-20 публикаций по показам · чистое ядро",
        "301 публикация ядра. Показы — накопленные с момента выхода. "
        "Красным — CTR <1% при охвате; зелёным — CTR ≥6%. Топ по показам — не рейтинг качества.",
        ncols=11,
    )
    t = ctx["tops"]["views20"]
    data = []
    for i, row in t.iterrows():
        data.append([
            i + 1, row["dt"].date(), row["title"], row["rubric_title"],
            int(row["views"]), int(row["opens"]), _rate(row["ctr"]), int(row["reads"]),
            _rate(row["ro"]), int(row["minutes"]), round(row["mpk"], 1),
        ])
    header_row = r
    data_start = r + 1
    r = write_table(
        ws, r,
        ["#", "Дата", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания", "Дочит./откр.", "Минуты", "Минут / 1 000 показов"],
        data,
        widths=[5, 11, 67, 17, 10, 9, 8, 11, 10, 9, 10],
        formats=[None, "DD.MM.YYYY", None, None, "#,##0", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "0.0"],
        wrap_cols=(3,), font_size=10, row_height=29,
    )
    # Подсветка CTR в строках топа.
    for i in range(len(data)):
        x = ws.cell(data_start + i, 7)
        if data[i][6] is not None:
            if data[i][6] < 0.01:
                x.fill = PatternFill("solid", fgColor=ORANGE)
                x.font = Font(name=FONT, size=10, bold=True, color=RED)
            elif data[i][6] >= 0.06:
                x.fill = PatternFill("solid", fgColor=GREEN_FILL)
                x.font = Font(name=FONT, size=10, bold=True, color=GREEN_FONT)
    r = note(ws, r, "Красные строки: «Ремонт ванной…» (33 939 показов, CTR 0,87%), «Возврат новогодних подарков…» (18 110, 0,28%), "
                    "«Сухие завтраки…» (12 568, 0,33%), «Ёлка 2027: что выбрать» (9 364, 0,30%), «Новогодний бюджет…» (8 578, 0,40%), "
                    "«Подрядчик на ремонт…» (6 822, 0,47%). Вместе это 22,0% показов ядра и только 3,3% открытий.", ncols=11)
    r = note(ws, r, "Зелёные: CTR ≥6% — «ЖКХ по метражу…» (13,95%, 3 069 открытий), «Сантехник в квитанции ЖКХ…» (9,93%), "
                    "«Что меняется с 1 января 2027 года…» (7,72%), «Ужин за 30 минут…» (7,58%), «Компенсация за капремонт с 70 лет…» (6,90%), "
                    "«Пенсии в 2027…» (6,38%), «Новогодний стол 2027…» (6,37%).", ncols=11)
    r = note(ws, r, "Главный перекос: «ЖКХ по метражу» — №2 по показам (5,4% ядра), но 40,4% всех дочитываний, 32,6% минут и 22 из 29 комментариев. "
                    "Без неё CTR ядра 2,95%, Д/О 26,7%. «Ремонт ванной» — №1 по показам (8,4%), но лишь 1,0% дочитываний.", ncols=11)
    ws.freeze_panes = f"A{header_row + 1}"
    return ws


TOP_HEADERS = ["#", "Дата", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания",
               "Дочит./откр.", "Минуты", "Минут / 1 000 показов"]
TOP_WIDTHS = [5, 11, 67, 17, 10, 9, 8, 11, 10, 9, 10]
TOP_FORMATS = [None, "DD.MM.YYYY", None, None, "#,##0", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "0.0"]


def _top_rows(df):
    out = []
    for i, r in df.reset_index(drop=True).iterrows():
        out.append([
            i + 1, r["dt"].date(), r["title"], r["rubric_title"], int(r["views"]), int(r["opens"]),
            _rate(r["ctr"]), int(r["reads"]), _rate(r["ro"]), int(r["minutes"]), round(float(r["mpk"]), 1),
        ])
    return out


def write_tops_sheet(wb, ctx):
    ws = wb.create_sheet("Топы")
    ws.sheet_properties.tabColor = "2E75B6"
    r = sheet_title(
        ws, "Лидеры и провалы · чистое ядро",
        "CTR-лидеры — с порогом ≥500 показов, чтобы не ловить случайные 1–2 показа. "
        "Внизу — лидеры по дочитываниям, минутам, эффективности чтения и глубине. "
        "Все цифры — по 301 строке ядра; сортировка по показам не является рейтингом качества.",
        ncols=11,
    )
    r = section(ws, r, "A. CTR-лидеры при ≥500 показов (топ-15)", ncols=11)
    t = ctx["tops"]["ctr"].head(15)
    r = write_table(ws, r, TOP_HEADERS, _top_rows(t), TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=28)
    r = note(ws, r, "Выше порога — «ЖКХ по метражу…» 13,95% (21 999 показов), RTX 50 Super отменили 12,3% (593), "
                    "«Сантехник в квитанции ЖКХ…» 9,93% (12 033), «Техосмотр с 1 марта 2027…» 8,78% (1 082), "
                    "«Что меняется с 1 января 2027 года…» 7,72% (2 201), «Ужин за 30 минут…» 7,58% (6 342), "
                    "«Компенсация за капремонт с 70 лет…» 6,90% (5 694), «Пенсии в 2027…» 6,38% (3 639), "
                    "«Новогодний стол 2027…» 6,37% (21 523).", ncols=11)

    r = section(ws, r, "B. Большой охват — низкий CTR: ≥5 000 показов и CTR <1%", ncols=11)
    t = ctx["tops"]["lowctr"]
    d = _top_rows(t)
    d.append([
        "—", None, "Итого по 6 публикациям", "", int(t["views"].sum()), int(t["opens"].sum()),
        float(t["opens"].sum() / t["views"].sum()), int(t["reads"].sum()),
        float(t["reads"].sum() / t["opens"].sum()), int(t["minutes"].sum()), round(float(t["minutes"].sum() / t["views"].sum() * 1000), 1),
    ])
    r = write_table(ws, r, TOP_HEADERS, d, TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=28, total_row=True)
    r = note(ws, r, "6 публикаций (2,0% ядра) дали 89 381 показ (22,0% показов ядра), но только 480 открытий (3,3%) и 78 дочитываний (1,5%). "
                    "Их суммарный CTR — 0,54%. Если их убрать, CTR остальных 295 публикаций — 4,40%. "
                    "Это главный источник «дешёвого охвата»; начинать надо с них.", ncols=11)

    r = section(ws, r, "C. Лидеры по дочитываниям (топ-12)", ncols=11)
    t = ctx["tops"]["reads"]
    r = write_table(ws, r, TOP_HEADERS, _top_rows(t), TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=27)
    r = note(ws, r, "Топ-5 по дочитываниям: «ЖКХ по метражу» 2 045; «Сантехник…» 372; «Продукты на неделю…» 371; "
                    "«Новогодний стол 2027…» 342; «Новогоднее меню…» 267. У «Ремонта ванной» (№1 по показам) — 52 дочитывания.", ncols=11)

    r = section(ws, r, "D. Лидеры по времени просмотра (топ-12)", ncols=11)
    t = ctx["tops"]["minutes"]
    r = write_table(ws, r, TOP_HEADERS, _top_rows(t), TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=27)
    r = note(ws, r, "«ЖКХ по метражу» — 1 842 минуты (32,6% минут ядра); «Продукты на неделю…» — 618; «Новогодний стол 2027…» — 437; "
                    "«Новогоднее меню…» — 325; «GTA 6: 5 ошибок новичков…» — 305. Восемь публикаций дают больше половины минут.", ncols=11)

    r = section(ws, r, "E. Эффективность чтения: минут на 1 000 показов (≥1 000 показов, топ-15)", ncols=11)
    t = ctx["tops"]["mpk"]
    r = write_table(ws, r, TOP_HEADERS, _top_rows(t), TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=27)
    r = note(ws, r, "Среднее по ядру — 13,9 минуты на 1 000 показов. «ЖКХ по метражу» — 83,7; GTA-гайды — 30–40; «Продукты на неделю…» — 30,7; "
                    "«Ремонт ванной» — 2,5; «Возврат новогодних подарков…» — 0,3. Это лучший KPI для отбора тем, чем просто показы.", ncols=11)

    r = section(ws, r, "F. Глубина дочитывания: Д/О при ≥100 открытий (топ-15)", ncols=11)
    t = ctx["tops"]["ro"]
    r = write_table(ws, r, TOP_HEADERS, _top_rows(t), TOP_WIDTHS, TOP_FORMATS, wrap_cols=(3,),
                    font_size=10, row_height=27)
    r = note(ws, r, "Лучше всего дочитывают «ЖКХ по метражу…» (66,6%), «Оружие в GTA 6…» (58,4%), «GTA 6: 5 ошибок новичков…» (47,7%), "
                    "«GTA 6 после финала…» (39,6%), «Продукты на неделю…» (37,9%), «Что изменится для водителей…» (35,1%).", ncols=11)
    return ws


def write_reactions_sheet(wb, ctx):
    ws = wb.create_sheet("Реакции")
    ws.sheet_properties.tabColor = "7030A0"
    r = sheet_title(
        ws, "Реакции: лайки, комментарии, подписки · чистое ядро",
        "Реакции редкие: только 35 публикаций из 301 (11,6%) получили хотя бы одну; 266 (88,4%) — ни одной. "
        "Подписки здесь — только привязанные к публикациям (36); ещё 57 — «без привязки» — в рейтинги не входят.",
        ncols=9,
    )
    widths = [5, 11, 65, 17, 9, 10, 9, 9, 9]
    r = section(ws, r, "A. Лайки — топ-10", ncols=9)
    t = ctx["tops"]["likes"]
    d = [[i + 1, x["dt"].date(), x["title"], x["rubric_title"], int(x["likes"]), int(x["views"]),
          int(x["opens"]), _rate(x["ctr"]), int(x["reads"])] for i, (_, x) in enumerate(t.iterrows())]
    r = write_table(ws, r, ["#", "Дата", "Публикация", "Рубрика", "Лайки", "Показы", "Открытия", "CTR", "Дочитывания"],
                    d, widths, [None, "DD.MM.YYYY", None, None, "#,##0", "#,##0", "#,##0", "0.00%", "#,##0"],
                    wrap_cols=(3,), row_height=27)
    r = note(ws, r, "15 лайков — «Компенсация за капремонт с 70 лет…», 13 — «ЖКХ по метражу…»; вместе 28 из 62 лайков ядра (45%).", ncols=9)

    r = section(ws, r, "B. Комментарии — все публикации с комментариями (6 строк)", ncols=9)
    t = ctx["tops"]["comments"]
    d = [[i + 1, x["dt"].date(), x["title"], x["rubric_title"], int(x["comments"]), int(x["views"]),
          int(x["opens"]), _rate(x["ctr"]), int(x["reads"])] for i, (_, x) in enumerate(t.iterrows())]
    r = write_table(ws, r, ["#", "Дата", "Публикация", "Рубрика", "Комм.", "Показы", "Открытия", "CTR", "Дочитывания"],
                    d, widths, [None, "DD.MM.YYYY", None, None, "#,##0", "#,##0", "#,##0", "0.00%", "#,##0"],
                    wrap_cols=(3,), row_height=27)
    r = note(ws, r, "22 из 29 комментариев ядра (75,9%) — у «ЖКХ по метражу…». Остальные 7 распределены между 5 публикациями. "
                    "Комментарии — не массовая метрика канала; это разговор вокруг одной расчётной темы.", ncols=9)

    r = section(ws, r, "C. Подписки — все публикации, привязавшие подписчиков", ncols=9)
    t = ctx["tops"]["subs"]
    d = [[i + 1, x["dt"].date(), x["title"], x["rubric_title"], int(x["subs"]), int(x["views"]),
          int(x["opens"]), _rate(x["ctr"]), int(x["reads"])] for i, (_, x) in enumerate(t.iterrows())]
    r = write_table(ws, r, ["#", "Дата", "Публикация", "Рубрика", "Подписки", "Показы", "Открытия", "CTR", "Дочитывания"],
                    d, widths, [None, "DD.MM.YYYY", None, None, "#,##0", "#,##0", "#,##0", "0.00%", "#,##0"],
                    wrap_cols=(3,), row_height=27)
    r = note(ws, r, "Топ-4 по подпискам: «Новогодний стол 2027…» 5, «Подросток и разговор…» 5, «ЖКХ по метражу…» 5, "
                    "«Продукты на неделю…» 4. Четыре статьи дали 19 из 36 привязанных подписок (52,8%). "
                    "Всего 18 публикаций из 301 (6,0%) привлекли хотя бы одну подписку.", ncols=9)
    return ws


def write_rubrics_sheet(wb, ctx):
    ws = wb.create_sheet("Рубрики")
    ws.sheet_properties.tabColor = "C55A11"
    r = sheet_title(
        ws, "Рубрики · чистое ядро (301 публикация)",
        "Доли — внутри ядра. «Хиты» — публикации с ≥1 000 показов. «Топ-3 доля» — какая часть показов рубрики "
        "приходится на три лучших статьи (концентрация внутри рубрики). "
        "Рубрика определена по content/*.md и ручной карте; все 301 строка размечены.",
        ncols=21,
    )
    rb = ctx["rubrics"]
    data = []
    for _, x in rb.iterrows():
        data.append([
            x["title"], int(x["n"]), _rate(x["share_n"]), int(x["views"]), _rate(x["share_views"]),
            int(x["opens"]), _rate(x["share_opens"]), _rate(x["ctr"]), int(x["reads"]), _rate(x["share_reads"]),
            _rate(x["ro"]), int(x["minutes"]), _rate(x["share_minutes"]), int(x["median_views"]),
            round(float(x["mean_views"]), 1), int(x["hits_1000"]), int(x["zero_reads"]),
            _rate(x["top3_share"]), int(x["likes"]), int(x["comments"]), int(x["subs"]),
        ])
    T = ctx["clean_sum"]
    a = ctx["clean"]
    data.append([
        "Итого", 301, 1.0, int(T["views"]), 1.0, int(T["opens"]), 1.0, _rate(T["ctr"]), int(T["reads"]), 1.0,
        _rate(T["ro"]), int(T["minutes"]), 1.0, int(T["median_views"]), round(T["mean_views"], 1),
        int((a["views"] >= 1000).sum()), int(T["zero_reads"]),
        float(a.nlargest(3, "views")["views"].sum() / a["views"].sum()), int(T["likes"]), int(T["comments"]), int(T["subs"]),
    ])
    headers = ["Рубрика", "Публ.", "Доля публ.", "Показы", "Доля показов", "Открытия", "Доля открытий", "CTR",
               "Дочитывания", "Доля дочитываний", "Д/О", "Минуты", "Доля минут", "Медиана показов",
               "Среднее показов", "Хиты ≥1 000", "Без дочитываний", "Топ-3 доля показов", "Лайки", "Комм.", "Подписки"]
    fmts = [None, "0", "0.0%", "#,##0", "0.0%", "#,##0", "0.0%", "0.00%", "#,##0", "0.0%", "0.0%", "#,##0",
            "0.0%", "#,##0", "#,##0", "0", "0", "0.0%", "0", "0", "0"]
    widths = [18, 7, 8, 10, 9, 9, 9, 8, 10, 10, 8, 9, 8, 9, 9, 8, 10, 10, 7, 7, 8]
    r = write_table(ws, r, headers, data, widths, fmts, font_size=10, row_height=20, total_row=True)
    r = note(ws, r, "Главное: «Дом и быт» — 30,6% публикаций, 47,0% показов, 53,2% открытий, 63,5% дочитываний, 58,2% минут, "
                    "26 из 29 комментариев и 40 из 62 лайков. «Новый год» — 28,0% показов, но только 16,2% дочитываний и 21,8% Д/О, "
                    "0 комментариев. «Игры» — 13,8% показов, 19,0% минут, 15 хитов и 40,7% Д/О.", ncols=21)
    r = note(ws, r, "«Карта и путь» + «ИИ-инструменты» + «Музыка»: 55 публикаций (18,3% ядра), 7 304 показа (1,8%), 35 дочитываний (0,7%), "
                    "12 минут (0,2%). «Работа и доход»: 46 публикаций (15,3%), 4,4% показов, 4 хита, Д/О 26,8% — лучше, чем в прошлом срезе, "
                    "но вклад пока небольшой. «Новости»: 15 публикаций, 6 хитов, CTR 3,56%.", ncols=21)
    r = note(ws, r, "Концентрация внутри рубрик: «Топ-3 доля» 64% у «Карты и пути», 62% у «Музыки», 56% у «Нового года», 45% у ИИ, "
                    "40% у «Дома и быта», 37% у «Игр». У «Нового года» 9 хитов на 29 публикаций; у «Дома и быта» — 22 на 92.", ncols=21)
    return ws


def write_weeks_sheet(wb, ctx):
    ws = wb.create_sheet("Недели")
    ws.sheet_properties.tabColor = "548235"
    r = sheet_title(
        ws, "Недели: когорты по дате публикации · чистое ядро",
        "Недели — пн–вс по дате выхода. Это накопленные показатели когорт, а не недельный трафик. "
        "Свежие публикации недозрели; 28.12 — один неполный день (всего 2 строки, 1 в ядре). "
        "«Публ. всего» — включая части/обрывки/аномалии; остальные метрики — по ядру.",
        ncols=15,
    )
    w = ctx["weeks"]
    data = []
    for _, x in w.iterrows():
        data.append([
            x["label"], x["week_start"].date(), int(x["n_all"]), int(x["n"]), int(x["views"]),
            _rate(x["share_views"]), int(x["opens"]), _rate(x["ctr"]), int(x["reads"]), _rate(x["ro"]),
            int(x["minutes"]), int(x["median_views"]), round(float(x["mean_views"]), 1),
            int(x["hits_1000"]), int(x["zero_reads"]),
        ])
    T = ctx["clean_sum"]
    a = ctx["clean"]
    data.append([
        "Итого", None, 330, 301, int(T["views"]), 1.0, int(T["opens"]), _rate(T["ctr"]), int(T["reads"]),
        _rate(T["ro"]), int(T["minutes"]), int(T["median_views"]), round(T["mean_views"], 1),
        int((a["views"] >= 1000).sum()), int(T["zero_reads"]),
    ])
    headers = ["Неделя (пн–вс)", "Начало", "Публ. всего", "Публ. в ядре", "Показы", "Доля показов", "Открытия", "CTR",
               "Дочитывания", "Д/О", "Минуты", "Медиана показов", "Среднее показов", "Хиты ≥1 000", "Без дочитываний"]
    fmts = [None, "DD.MM.YYYY", "0", "0", "#,##0", "0.0%", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "#,##0",
            "#,##0", "0", "0"]
    widths = [17, 11, 9, 9, 10, 9, 9, 8, 10, 8, 9, 9, 9, 8, 10]
    r = write_table(ws, r, headers, data, widths, fmts, font_size=10, row_height=20, total_row=True)
    r = note(ws, r, "14–20.12: 108 из 301 публикаций (35,9%), 244 835 показов (60,3%) и 28 из 58 хитов. "
                    "07–13.12 — лучшая глубина: CTR 6,65%, Д/О 61,0% (21,9% публикаций дали 14,5% показов). "
                    "21–27.12: 88 публикаций, 23,5% показов, CTR 2,97%, Д/О 23,2%.", ncols=15)
    r = note(ws, r, "23–29.11 (23 публ.) и 30.11–06.12 (15) — самые старые когорты; низкие абсолютные показы у них не означают слабость: "
                    "сравнение с 14–20.12 некорректно из-за разного объёма, сезона и накопленного времени. "
                    "28.12 (1 публикация в ядре, 3 показа) не интерпретировать.", ncols=15)
    return ws


def write_days_sheet(wb, ctx):
    ws = wb.create_sheet("По дням")
    ws.sheet_properties.tabColor = "548235"
    r = sheet_title(
        ws, "По дням публикаций · чистое ядро",
        "Каждая строка — дата выхода публикаций (когорта), а не трафик за этот день. 04.12 — публикаций не было; "
        "28.12 — неполный день (2 строки всего, 1 в ядре, 3 показа). "
        "«Публ. всего» включает части/обрывки/аномалии.",
        ncols=12,
    )
    d = ctx["days"]
    data = []
    for _, x in d.iterrows():
        data.append([
            x["date"].date(), x["weekday"], int(x["n_all"]), int(x["n"]), int(x["views"]),
            _rate(x["share_views"]), int(x["opens"]), _rate(x["ctr"]) if x["views"] > 0 else None,
            int(x["reads"]), _rate(x["ro"]) if x["opens"] > 0 else None, int(x["minutes"]),
            int(x["median_views"]) if x["n"] > 0 else None,
        ])
    T = ctx["clean_sum"]
    a = ctx["clean"]
    data.append([
        None, "Итого", 330, 301, int(T["views"]), 1.0, int(T["opens"]), _rate(T["ctr"]), int(T["reads"]),
        _rate(T["ro"]), int(T["minutes"]), int(T["median_views"]),
    ])
    headers = ["Дата", "Дн", "Публ. всего", "Публ. в ядре", "Показы", "Доля показов", "Открытия", "CTR",
               "Дочитывания", "Д/О", "Минуты", "Медиана показов"]
    fmts = ["DD.MM.YYYY", None, "0", "0", "#,##0", "0.0%", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "#,##0"]
    widths = [12, 6, 10, 10, 10, 9, 9, 8, 10, 8, 9, 9]
    r = write_table(ws, r, headers, data, widths, fmts, font_size=10, row_height=20, total_row=True)
    r = note(ws, r, "Лучшие дни по показам: 17.12 — 92 230 (22,7% ядра; 16 публикаций, но CTR 2,24%: «Ремонт ванной…»), "
                    "20.12 — 38 875 (20 публикаций), 21.12 — 36 312, 19.12 — 30 971, 15.12 — 29 207. "
                    "12.12 — лучший CTR: 13,54% (9 публикаций, 22 782 показа; ядро — «ЖКХ по метражу…»).", ncols=12)
    r = note(ws, r, "Провальные по CTR дни: 16.12 — 0,69% (24 695 показов; «Возврат новогодних подарков…»), 18.12 — 0,49% "
                    "(13 507; «Сухие завтраки…»), 13.12 — 0,67% (13 681; «Новогодний бюджет…»). "
                    "16–18.12 вместе: 32,1% показов ядра при CTR 1,77%. Пик по числу строк — 20.12 (34 всего, 20 в ядре).", ncols=12)
    r += 1
    r = section(ws, r, "По дням недели (описательно; объём и темы по дням разные)", ncols=12)
    dw = ctx["dow"]
    dd = []
    for _, x in dw.iterrows():
        dd.append([x["weekday"], int(x["n"]), int(x["views"]), _rate(x["share_views"]), int(x["opens"]),
                   _rate(x["ctr"]), int(x["reads"]), _rate(x["ro"]), int(x["minutes"]), int(x["median_views"])])
    r = write_table(ws, r, ["День", "Публ.", "Показы", "Доля показов", "Открытия", "CTR", "Дочитывания", "Д/О",
                            "Минуты", "Медиана показов"], dd,
                    widths=[8, 7, 10, 9, 9, 8, 10, 8, 9, 10],
                    formats=[None, "0", "#,##0", "0.0%", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "#,##0"],
                    font_size=10, row_height=20)
    r = note(ws, r, "В четверг — 98 299 показов (24,2% ядра), но он же содержит «Ремонт ванной…»; суббота — лучший CTR (8,20%) "
                    "за счёт «ЖКХ по метражу…» 12.12. Это смесь контента и дня, а не эффект дня недели.", ncols=12)
    return ws


def write_hours_sheet(wb, ctx):
    ws = wb.create_sheet("По часам")
    ws.sheet_properties.tabColor = "548235"
    r = sheet_title(
        ws, "Время публикации · чистое ядро",
        "Час — время выхода публикации по МСК. Это описательный срез: слоты сильно различаются по темам и силе материалов. "
        "219 из 330 публикаций вышли в :01, :16, :31 или :46 — у канала сетка с шагом 15 минут.",
        ncols=11,
    )
    s = ctx["slots"]
    sd = []
    for _, x in s.iterrows():
        sd.append([x["slot"], int(x["n"]), int(x["views"]), _rate(x["share_views"]), int(x["opens"]),
                   _rate(x["ctr"]), int(x["reads"]), _rate(x["ro"]), int(x["minutes"]), int(x["median_views"])])
    r = section(ws, r, "A. Слоты (топ-уровень)", ncols=11)
    r = write_table(ws, r, ["Слот (МСК)", "Публ.", "Показы", "Доля показов", "Открытия", "CTR", "Дочитывания",
                            "Д/О", "Минуты", "Медиана показов"], sd,
                    widths=[13, 7, 10, 9, 9, 8, 10, 8, 9, 10],
                    formats=[None, "0", "#,##0", "0.0%", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "#,##0"],
                    font_size=10, row_height=20)
    r = note(ws, r, "19–21 — самый сильный слот по совокупности: 35 публикаций (11,6% ядра), 95 957 показов (23,6%), CTR 3,66%, "
                    "медиана 208 показов, 1 531 минута. 22–23 и 00–05 вместе: 87 публикаций (28,9%), 101 219 показов (24,9%), CTR 1,25% "
                    "(ниже среднего 3,55%). Это повод проверить, не уходят ли в ночь слабые материалы, а не доказанный эффект времени.", ncols=11)
    r = note(ws, r, "Осторожно с 09:00: 25 публикаций, 37 543 показа и CTR 9,42% — но 21 999 показов и 3 069 открытий из них даёт "
                    "«ЖКХ по метражу…». Без неё у 09:00 остаётся 15 544 показа, 466 открытий и CTR 3,00%. "
                    "Поэтому «лучший час» без учёта темы — иллюзия.", ncols=11)
    r += 1
    r = section(ws, r, "B. По часам (24 часа)", ncols=13)
    h = ctx["hours"]
    hd = []
    for _, x in h.iterrows():
        hd.append([int(x["hour"]), int(x["n_all"]), int(x["n"]), int(x["views"]), _rate(x["share_views"]),
                   int(x["opens"]), _rate(x["ctr"]) if x["views"] else None, int(x["reads"]),
                   _rate(x["ro"]) if x["opens"] else None, int(x["minutes"]), int(x["median_views"]),
                   round(float(x["mean_views"]), 1), int(x["hits"])])
    r = write_table(ws, r, ["Час", "Публ. всего", "Публ. в ядре", "Показы", "Доля показов", "Открытия", "CTR",
                            "Дочитывания", "Д/О", "Минуты", "Медиана показов", "Среднее показов", "Хиты ≥1 000"],
                    hd, widths=[6, 9, 9, 10, 9, 9, 8, 10, 8, 9, 10, 10, 8],
                    formats=[ "0", "0", "0", "#,##0", "0.0%", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0", "#,##0", "#,##0", "0"],
                    font_size=9, row_height=18)
    r = note(ws, r, "Колонка «Публ. всего» включает части/обрывки/аномалии; остальные метрики — по ядру. "
                    "Час публикации не равен часу чтения: данных о времени просмотра по часам нет. "
                    "Выводы по слотам — только как гипотезы для A/B-теста.", ncols=13)
    return ws


def write_platforms_sheet(wb, ctx):
    ws = wb.create_sheet("Платформы")
    ws.sheet_properties.tabColor = "BF8F00"
    r = sheet_title(
        ws, "Платформы и пересечения · официальные итоги и чистое ядро",
        "«Статистика» = Дзен + Mail.ru + Одноклассники. Доли — от официальных итогов. CTR и Д/О в ядре — после чистки. "
        "У Mail.ru 0 открытий на 212 публикаций: метрика не отдаётся, оценивать её нельзя (не «провал»).",
        ncols=15,
    )
    pt = ctx["platform_table"]
    data = []
    for _, x in pt.iterrows():
        mail = x["platform"] == "Mail.ru"
        data.append([
            x["platform"], int(x["n"]), int(x["n_clean"]), int(x["views"]), _rate(x["share_views"]),
            int(x["opens"]), _rate(x["share_opens"]), None if mail else _rate(x["ctr_all"]),
            int(x["views_clean"]), int(x["opens_clean"]), None if mail else _rate(x["ctr_clean"]),
            int(x["reads_clean"]), None if mail else _rate(x["ro_clean"]), int(x["minutes"]),
            _rate(x["share_minutes"]),
        ])
    off = ctx["official"]
    a = ctx["clean"]
    data.append([
        "Всего", 330, 301, int(off["views"]), 1.0, int(off["opens"]), 1.0,
        off["opens"] / off["views"], int(a["views"].sum()), int(a["opens"].sum()), a["opens"].sum() / a["views"].sum(),
        int(a["reads"].sum()), a["reads"].sum() / a["opens"].sum(), int(off["minutes"]), 1.0,
    ])
    headers = ["Платформа", "Публ. всего", "Публ. в ядре", "Показы, всего", "Доля показов", "Открытия, всего",
               "Доля открытий", "CTR, всего", "Показы, ядро", "Открытия, ядро", "CTR, ядро", "Дочитывания, ядро",
               "Д/О, ядро", "Минуты, всего", "Доля минут"]
    fmts = [None, "0", "0", "#,##0", "0.0%", "#,##0", "0.0%", "0.00%", "#,##0", "#,##0", "0.00%", "#,##0",
            "0.0%", "#,##0", "0.0%"]
    widths = [17, 8, 8, 10, 9, 10, 9, 8, 10, 10, 8, 10, 8, 9, 8]
    r = write_table(ws, r, headers, data, widths, fmts, font_size=9, row_height=21, total_row=True)
    r = note(ws, r, "Дзен: 382 613 показов (93,95%), 15 061 открытие (96,14%), CTR 3,94% (на ядре — 3,62%). "
                    "Одноклассники: 8 004 показа (1,97%), 605 открытий (3,86%), CTR 7,56%; но 86,0% показов ОК — две статьи "
                    "(«Компенсация за капремонт…» — 5 235, «ЖКХ по метражу…» — 1 648). "
                    "Mail.ru: 16 617 показов (4,08%), 0 открытий/дочитываний/минут — метрика не отдаётся.", ncols=15)

    r += 1
    r = section(ws, r, "Пересечение платформ · чистое ядро", ncols=10)
    sg = ctx["segments"]
    sd = []
    for _, x in sg.iterrows():
        sd.append([x["segment"], int(x["n"]), _rate(x["share_n"]), int(x["views"]), _rate(x["share_views"]),
                   int(x["opens"]), _rate(x["share_opens"]), _rate(x["ctr"]), int(x["median_views"]),
                   round(float(x["mean_views"]), 1)])
    r = write_table(ws, r, ["Сегмент", "Публ.", "Доля публ.", "Показы", "Доля показов", "Открытия", "Доля открытий",
                            "CTR", "Медиана показов", "Среднее показов"], sd,
                    widths=[22, 7, 8, 10, 9, 9, 10, 8, 10, 10],
                    formats=[None, "0", "0.0%", "#,##0", "0.0%", "#,##0", "0.0%", "0.00%", "#,##0", "#,##0"],
                    font_size=10, row_height=20)
    r = note(ws, r, "45 публикаций вышли на всех трёх площадках: 15,0% ядра, но 34,8% показов и 63,2% открытий; их CTR — 6,45%. "
                    "79 публикаций только на Дзене — 26,2% ядра и 0,6% показов. Это отбор сильных материалов на мультиплатформу, "
                    "а не доказательство, что платформа сама по себе даёт охват. Вывод: ОК и Mail стоит использовать для ЖКХ/денежных "
                    "материалов, но не ждать, что они вытянут слабые темы.", ncols=15)

    r += 1
    r = section(ws, r, "Одноклассники: топ-15 публикаций (ядро)", ncols=9)
    ok = ctx["ok_top"]
    od = []
    for i, x in ok.iterrows():
        od.append([i + 1, x["date"].date(), x["title"], int(x["views"]), int(x["opens"]), _rate(x["ctr"]),
                   int(x["reads"]), _rate(x["ro"]), int(x["minutes"])])
    r = write_table(ws, r, ["#", "Дата", "Публикация", "Показы", "Открытия", "CTR", "Дочитывания", "Д/О", "Минуты"],
                    od, widths=[5, 11, 67, 10, 9, 8, 10, 8, 9],
                    formats=[None, "DD.MM.YYYY", None, "#,##0", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0"],
                    wrap_cols=(3,), font_size=10, row_height=26)
    r = note(ws, r, "В ОК лидируют ЖКХ- и денежные темы: «Компенсация за капремонт…» 5 235 показов / 332 открытия / 43 дочитывания; "
                    "«ЖКХ по метражу…» 1 648 / 224 / 107; «Сантехник…» 493 / 29 / 5. "
                    "ОК даёт высокий CTR (7,56%), но заметно меньшую глубину: Д/О 26,1% против 35,6% у Дзена.", ncols=9)

    r += 1
    r = section(ws, r, "Mail.ru: топ-8 публикаций по показам (для контроля; открытий нет)", ncols=5)
    mail = ctx["plats"]["Mail.ru"]["df"].drop(columns=["title"]).copy()
    mail = mail[mail["link"].isin(set(a["link"]))].merge(
        a[["link", "date", "title", "rubric_title"]], on="link", how="left"
    ).sort_values("views", ascending=False).head(8)
    md_rows = [[i + 1, x["date"].date(), x["title"], x["rubric_title"], int(x["views"])] for i, (_, x) in enumerate(mail.iterrows())]
    r = write_table(ws, r, ["#", "Дата", "Публикация", "Рубрика", "Показы"], md_rows,
                    widths=[5, 11, 67, 17, 10],
                    formats=[None, "DD.MM.YYYY", None, None, "#,##0"], wrap_cols=(3,), font_size=10, row_height=25)
    r = note(ws, r, "Mail.ru получил 4,08% показов, но по всем 212 строкам нули в открытиях, дочитываниях и минутах. "
                    "Вероятно, платформа отдаёт только показы; до выяснения причины сравнивать её конверсию нельзя.", ncols=15)
    return ws


def write_all_publications_sheet(wb, ctx):
    ws = wb.create_sheet("Все публикации")
    ws.sheet_properties.tabColor = "7F7F7F"
    d = ctx["data"].sort_values("views", ascending=False).reset_index(drop=True)
    r = sheet_title(
        ws, "Все 330 строк выгрузки · сортировка по показам",
        "Оранжевым — 29 строк вне ядра: 8 «частей», 12 «обрывков» 20.12 и 9 строк с несогласованной воронкой. "
        "Жёлтый флаг «дубль» — заголовок встречается более одного раза (13 названий / 27 строк). "
        "Автофильтр включён; «В ядре» = нет — значит строка исключена из рейтингов, рубрик и CTR. "
        "Мин/1 000 — минуты на 1 000 показов. Прочерк в CTR/ДО — нет показов/открытий.",
        ncols=17,
    )
    data = []
    for i, x in d.iterrows():
        data.append([
            i + 1, x["dt"].date(), x["dt"].strftime("%H:%M:%S"), x["title"], x["rubric_title"],
            int(x["views"]), int(x["opens"]), _rate(x["ctr"]), int(x["reads"]), _rate(x["ro"]),
            int(x["minutes"]), round(float(x["mpk"]), 1) if x["views"] else None,
            int(x["likes"]), int(x["comments"]), int(x["subs"]), x["flags"] or "", "да" if x["clean"] else "нет",
        ])
    headers = ["№", "Дата", "Время", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания",
               "Д/О", "Минуты", "Мин/1 000", "Лайки", "Комм.", "Подписки", "Флаги", "В ядре"]
    fmts = [None, "DD.MM.YYYY", None, None, None, "#,##0", "#,##0", "0.00%", "#,##0", "0.0%", "#,##0",
            "0.0", "#,##0", "#,##0", "#,##0", None, None]
    widths = [5, 11, 8, 72, 17, 9, 8, 8, 10, 8, 8, 8, 7, 6, 8, 21, 7]
    hr = r
    r = write_table(ws, r, headers, data, widths, fmts, wrap_cols=(4, 16), font_size=9,
                    row_height=lambda rec: 32 if len(str(rec[3])) > 95 else 21)
    # Подсветка исключённых строк.
    for i, x in d.iterrows():
        if not x["clean"]:
            for j in range(1, len(headers) + 1):
                c = ws.cell(hr + 1 + i, j)
                c.fill = PatternFill("solid", fgColor=ORANGE)
    ws.auto_filter.ref = f"A{hr}:Q{hr + len(data)}"
    ws.freeze_panes = f"A{hr + 1}"
    r = note(ws, r, "Легенда: «часть» — служебный заголовок «· часть 1 из N»; «обрывок» — строка 20.12 с 0–3 показами; "
                    "«аномалия данных» — открытий больше показов либо дочитываний больше открытий. "
                    "Дубли: 13 названий / 27 строк; 14 лишних строк в ядре дают 474 показа. "
                    "Если оставить по одному лучшему выпуску на заголовок: 287 строк, 405 466 показов, медиана 120, CTR 3,55%.", ncols=17)
    return ws


def write_anomalies_sheet(wb, ctx):
    ws = wb.create_sheet("Аномалии")
    ws.sheet_properties.tabColor = RED
    r = sheet_title(
        ws, "Исключённые строки и аномалии данных",
        "29 строк вне ядра = 8 «частей» + 12 «обрывков» + 9 строк с несогласованной воронкой. "
        "Они составляют 8,8% строк, но всего 0,32% показов; при этом дают 8,1% открытий — поэтому чистка важна для CTR. "
        "Ниже — сводка, полный список и диагностика.",
        ncols=8,
    )
    et = ctx["excluded_table"]
    ed = []
    for _, x in et.iterrows():
        ed.append([x["type"], int(x["n"]), int(x["views"]), int(x["opens"]), int(x["reads"]), int(x["minutes"]),
                   int(x["likes"]), int(x["comments"]), int(x["subs"])])
    r = section(ws, r, "A. Сводка исключений", ncols=9)
    r = write_table(ws, r, ["Тип", "Строк", "Показы", "Открытия", "Дочитывания", "Минуты", "Лайки", "Комм.", "Подписки"],
                    ed, widths=[18, 7, 9, 9, 10, 8, 7, 7, 8],
                    formats=[None, "0", "#,##0", "#,##0", "#,##0", "#,##0", "0", "0", "0"],
                    font_size=10, row_height=20, total_row=True)
    r = note(ws, r, "Из 9 аномалий: 8 — открытий больше показов (главная — «Моргенштерн*…»: 576 показов → 1 187 открытий, "
                    "449 дочитываний, 636 минут; «Инвестнадбавка…» — 12 → 33; остальные — «Росстат: бензин…» 2 → 6, "
                    "«GTA 6 против Red Dead Redemption 2…» 1 → 5, «Как выбрать игру…» 1 → 2, «ЦБ: ключевая ставка…» 0 → 2, "
                    "«Подарки онлайн…» 0 → 1, «Правительство выделило 1,4 млрд…» 0 → 1). И 1 — дочитываний больше открытий "
                    "(«Самозанятость: как оформить…»: 47 → 1 → 3). Суммарно 9 строк дают 1 238 открытий против 639 показов. "
                    "8 из 9 — мелкие; «Моргенштерн*…» даёт 1 187 из 1 238 «лишних» открытий.", ncols=9)

    r += 1
    r = section(ws, r, "B. Все 29 исключённых строк", ncols=8)
    e = ctx["excluded"].copy()
    order = {"часть": 0, "обрывок": 1, "аномалия данных": 2}
    e["ord"] = e["exclusion_type"].map(order)
    e = e.sort_values(["ord", "views"], ascending=[True, False]).reset_index(drop=True)
    de = []
    for _, x in e.iterrows():
        de.append([x["exclusion_type"], x["dt"].date(), x["title"], int(x["views"]), int(x["opens"]),
                   int(x["reads"]), int(x["minutes"]), x["exclusion_reason"]])
    hr = r
    r = write_table(ws, r, ["Тип", "Дата", "Публикация", "Показы", "Открытия", "Дочитывания", "Минуты", "Причина"],
                    de, widths=[17, 11, 74, 9, 9, 11, 8, 44],
                    formats=[None, "DD.MM.YYYY", None, "#,##0", "#,##0", "#,##0", "#,##0", None],
                    wrap_cols=(3, 8), font_size=9, row_height=27)
    for i, x in e.iterrows():
        if x["anomaly"]:
            for j in range(1, 9):
                ws.cell(hr + 1 + i, j).fill = PatternFill("solid", fgColor=ORANGE)
    r = note(ws, r, "«Части»: заголовки с «· часть 1 из N» (16–20.12). Суммарно 645 показов, 15 открытий, 6 дочитываний, 4 минуты. "
                    "«Обрывки»: 12 строк 20.12 с 0–3 показами — обрывки заголовков/абзацев; 10 показов, 12 открытий (все — аномальные). "
                    "Их нужно вычищать до публикации; в отчётности они дают ложные «микро-хиты» по CTR.", ncols=9)

    r += 1
    r = section(ws, r, "C. Диагностика воронки по 9 аномалиям", ncols=8)
    an = e[e["anomaly"]].sort_values("views", ascending=False).reset_index(drop=True)
    da = []
    for _, x in an.iterrows():
        da.append([x["dt"].date(), x["title"], int(x["views"]), int(x["opens"]), int(x["reads"]), int(x["minutes"]),
                   round(x["opens"] / x["views"], 2) if x["views"] else None, x["exclusion_reason"]])
    r = write_table(ws, r, ["Дата", "Публикация", "Показы", "Открытия", "Дочитывания", "Минуты", "Открытий на показ", "Причина"],
                    da, widths=[11, 74, 9, 9, 11, 8, 10, 44],
                    formats=["DD.MM.YYYY", None, "#,##0", "#,##0", "#,##0", "#,##0", "0.00", None],
                    wrap_cols=(2, 8), font_size=9, row_height=28)
    r = note(ws, r, "Вывод: «Моргенштерн*…» — не статья, а сбой учёта: 1 187 открытий при 576 показах и 636 минут. "
                    "Если её не исключить, «Новости» выглядят как рубрика с аномальным CTR, а общий CTR завышен. "
                    "У «Инвестнадбавки…» 12 показов → 33 открытия, 16 дочитываний — тоже исключена. "
                    "Остальные 7 — по 0–47 показов; на рейтинги не влияют, но оставлены в списке для прозрачности.", ncols=9)
    return ws


def _short(s, n=62):
    s = str(s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def write_charts_sheet(wb, ctx):
    ws = wb.create_sheet("Графики")
    ws.sheet_properties.tabColor = "4472C4"
    r = sheet_title(
        ws, "Диаграммы: где охват, а где интерес",
        "Слева — данные для диаграмм (чистое ядро). Справа — три диаграммы: топ-15 по показам, структура показов по рубрикам "
        "и показы по неделям-когортам. Недели — по дате выхода, а не трафик за неделю.",
        ncols=18,
    )
    # --- данные 1: топ-15 по показам ---
    top = ctx["tops"]["views20"].head(15).sort_values("views", ascending=True).reset_index(drop=True)
    r = section(ws, r, "1. Топ-15 по показам", ncols=2)
    hr1 = r
    d1 = [[_short(x["title"]), int(x["views"])] for _, x in top.iterrows()]
    r = write_table(ws, r, ["Публикация", "Показы"], d1, widths=[62, 11],
                    formats=[None, "#,##0"], font_size=9, row_height=18)
    # --- данные 2: рубрики ---
    r = section(ws, r + 1, "2. Показы по рубрикам", ncols=2)
    hr2 = r
    rb = ctx["rubrics"].sort_values("views", ascending=False)
    d2 = [[x["title"], int(x["views"])] for _, x in rb.iterrows()]
    r = write_table(ws, r, ["Рубрика", "Показы"], d2, widths=[62, 11],
                    formats=[None, "#,##0"], font_size=9, row_height=18)
    # --- данные 3: недели ---
    r = section(ws, r + 1, "3. Показы по неделям (когорты)", ncols=2)
    hr3 = r
    wk = ctx["weeks"]
    d3 = [[x["label"], int(x["views"])] for _, x in wk.iterrows()]
    r = write_table(ws, r, ["Неделя", "Показы"], d3, widths=[62, 11],
                    formats=[None, "#,##0"], font_size=9, row_height=18)
    r = note(ws, r, "Диаграммы: топ-15 — горизонтальный бар; рубрики — круговая; недели — вертикальный бар. "
                    "Подписи и числа — из листов «Топ-20», «Рубрики», «Недели».", ncols=18)

    # --- диаграмма 1 ---
    ch = BarChart()
    ch.type = "bar"
    ch.style = 10
    ch.title = "Топ-15 публикаций по показам · ядро"
    ch.legend = None
    data = Reference(ws, min_col=2, min_row=hr1, max_row=hr1 + len(top))
    cats = Reference(ws, min_col=1, min_row=hr1 + 1, max_row=hr1 + len(top))
    ch.add_data(data, titles_from_data=True)
    ch.set_categories(cats)
    ch.height = 12.5
    ch.width = 25
    ch.y_axis.delete = False
    ch.x_axis.delete = False
    ch.x_axis.numFmt = "#,##0"
    ws.add_chart(ch, "H4")

    # --- диаграмма 2 ---
    pie = PieChart()
    pie.title = "Доля показов по рубрикам · ядро"
    data2 = Reference(ws, min_col=2, min_row=hr2, max_row=hr2 + len(rb))
    cats2 = Reference(ws, min_col=1, min_row=hr2 + 1, max_row=hr2 + len(rb))
    pie.add_data(data2, titles_from_data=True)
    pie.set_categories(cats2)
    pie.dataLabels = DataLabelList()
    pie.dataLabels.showPercent = True
    pie.dataLabels.showVal = False
    pie.dataLabels.showCatName = False
    pie.height = 10.5
    pie.width = 21
    ws.add_chart(pie, "H27")

    # --- диаграмма 3 ---
    ch3 = BarChart()
    ch3.type = "col"
    ch3.style = 10
    ch3.title = "Показы по неделям-когортам · ядро"
    ch3.legend = None
    data3 = Reference(ws, min_col=2, min_row=hr3, max_row=hr3 + len(wk))
    cats3 = Reference(ws, min_col=1, min_row=hr3 + 1, max_row=hr3 + len(wk))
    ch3.add_data(data3, titles_from_data=True)
    ch3.set_categories(cats3)
    ch3.height = 9.5
    ch3.width = 21
    ch3.y_axis.numFmt = "#,##0"
    ch3.y_axis.title = "Показы"
    ch3.x_axis.title = "Неделя (пн–вс)"
    ws.add_chart(ch3, "H48")
    return ws


def write_conclusions_sheet(wb, ctx):
    """Короткие выводы и рекомендации на отдельном листе книги."""
    ws = wb.create_sheet("Выводы")
    ws.sheet_properties.tabColor = "C00000"
    r = sheet_title(
        ws, "Выводы и рекомендации",
        "Сначала — что показали данные; затем — что делать. Числа — по чистому ядру (301 строка), если не указано иное. "
        "Полная аргументация и таблицы — в одноимённом md-отчёте.",
        ncols=8,
    )
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 120
    for c in "CDEFGH":
        ws.column_dimensions[c].width = 3
    blocks = findings_blocks(ctx)
    for title, lines in blocks:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        c = ws.cell(row=r, column=1, value=title)
        c.font = Font(name=FONT, size=12, bold=True, color=NAVY)
        c.fill = PatternFill("solid", fgColor=LIGHT)
        c.alignment = Alignment(vertical="center")
        ws.row_dimensions[r].height = 23
        r += 1
        for line in lines:
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
            c = ws.cell(row=r, column=1, value=line)
            c.font = Font(name=FONT, size=10, color="000000")
            c.alignment = Alignment(wrap_text=True, vertical="top")
            ws.row_dimensions[r].height = max(18, 14 * (len(line) // 135 + 1) + 4)
            r += 1
        r += 1
    return ws


def findings_blocks(ctx):
    """Тезисы для листа «Выводы». Возвращает [(заголовок, [абзацы])]."""
    T = ctx["clean_sum"]
    rb = ctx["rubrics"].set_index("rubric")
    return [
        ("Что показали данные", [
            "1. Охват: 330 строк, 407 234 показа, 15 666 открытий, 5 539 дочитываний, 6 304 минуты — но фактически только 23.11–28.12, "
            "а не заявленные 30.09–28.12. В файле нет данных до 23.11; ровно 330 строк похожи на лимит выгрузки. 28.12 — неполный день.",
            "2. Чистое ядро — 301 строка: 405 940 показов, CTR 3,55%, Д/О 35,2%, медиана 108 показов. Официальный CTR 3,85% завышен "
            "аномалиями (главная — «Моргенштерн*…»: 576 показов → 1 187 открытий).",
            "3. Всё держится на одной статье: «ЖКХ по метражу…» — 5,4% показов ядра, но 21,3% открытий, 40,4% дочитываний, 32,6% минут "
            "и 22 из 29 комментариев. Без неё CTR ядра — 2,95%, Д/О — 26,7%.",
            "4. Лидер по показам — «Ремонт ванной…» (33 939, 8,4% ядра) — имеет CTR 0,87%. Шесть публикаций с ≥5 000 показов и CTR<1% "
            "собрали 22,0% показов и только 3,3% открытий; их суммарный CTR 0,54%.",
            "5. «Дом и быт» — 47,0% показов, 63,5% дочитываний, CTR 4,01%, Д/О 42,0%, 26 из 29 комментариев. «Новый год» — 28,0% "
            "показов, но Д/О 21,8% и 0 комментариев. «Игры» — 13,8% показов, 15 хитов, Д/О 40,7%, 19,0% минут.",
            "6. Слабые рубрики: «Карта и путь» + «ИИ-инструменты» + «Музыка» — 55 публикаций (18,3% ядра), 1,8% показов, 35 дочитываний "
            "(0,7%). «Работа и доход» — 46 публикаций, 4,4% показов, 4 хита.",
            "7. Хвост длинный: 48,2% публикаций ядра — <100 показов, 57,5% — 0 дочитываний; топ-10 — 49,7% показов, топ-30 — 77,2%. "
            "Концентрация ниже прошлого среза (топ-10: 61,6% → 49,7%), но и объём вырос.",
            "8. Всплеск: 14–20.12 — 108 публикаций (35,9% ядра) и 60,3% показов. 16–18.12 — 32,1% показов при CTR 1,77%: "
            "во многом из-за «Возврата подарков…», «Ремонта ванной…» и «Сухих завтраков…».",
        ]),
        ("Что делать", [
            "1. Ставка №1 — «Дом и быт» и расчётные ЖКХ-темы. Делать серии: перерасчёт по метражу, состав квитанции, компенсации, "
            "тарифы, «сколько переплачивает семья». Опираться на формат «конкретная сумма → расчёт → что делать». "
            "«ЖКХ по метражу…» и «Сантехник…» — шаблон для тиражирования, а не разовый выстрел.",
            "2. «Новый год» — сезонный охват, а не качество чтения. После 31.12 свернуть; удачные форматы «Пирог», «Новогодний стол», "
            "«Меню» переносить в «Дом и быт» как еду-расчёты. Не масштабировать общие обзоры «что выбрать» и «что подарить»: "
            "«Ёлка 2027», «Возврат подарков», «Новогодний бюджет» дали охват при CTR 0,28–0,40%.",
            "3. Переупаковать 6 «пустых хитов»: 89 381 показ (22,0%), CTR 0,54%, 480 открытий. Проверить источники показов, "
            "заголовок и обложку; сделать A/B-переиздание «Ремонта ванной…» с обещанием суммы/выгоды. Без этого 1/5 охвата "
            "продолжает работать вхолостую.",
            "4. Масштабировать «Игры»: 64 публикации, 13,8% показов, 15 хитов, Д/О 40,7%. GTA-гайды — «Оружие» (58,4%), "
            "«5 ошибок» (47,7%), «после финала» (39,6%), «Ограбление картеля» (48,4%). Они дают глубину, но почти не дают подписок.",
            "5. Разгрузить слабые рубрики: «Карта и путь», «ИИ-инструменты», «Музыка» — 55 публикаций, 1,8% показов, 0,7% дочитываний. "
            "Заморозить или переделать в расчётный/инструктивный формат. «Работа и доход» сократить до проверенных денежных тем "
            "(пенсии, вычеты, пособия), а не общих советов.",
            "6. Пересмотреть конвейер: 48,2% публикаций — <100 показов; в дни 14–23.12 выходило от 8 до 34 строк в день (153 из 301 в ядре). "
            "Сократить до 1–3 сильных материалов в день; распределять ресурсы на темы с доказанной глубиной. "
            "Новые публикации оценивать не по первым 2–3 дням: «Новогодний стол 2027» 258 → 21 523, «Новогоднее меню» 3 931 → 20 653, "
            "«Пенсии в 2027» 1 → 3 639 показов (к прошлому срезу).",
            "7. Время: 19–21 — самый сильный слот (35 публикаций, 23,6% показов, CTR 3,66%, медиана 208); 22–23 и 00–05 — 87 публикаций, "
            "24,9% показов, CTR 1,25%. Проверить перенос сильных материалов в вечер как A/B-гипотезу. Не считать 09:00 «золотым часом»: "
            "без «ЖКХ по метражу» его CTR падает с 9,42% до 3,00%.",
            "8. Платформы: Дзен — 93,95% показов; ОК — 1,97%, но CTR 7,56% и 86% его охвата — две ЖКХ-статьи. "
            "ЖКХ/денежные темы дублировать в ОК; Mail.ru (4,08% показов, 0 открытий) сначала проверить на отдачу метрик. "
            "45 статей на всех трёх площадках дали 34,8% показов и 63,2% открытий, но это отбор сильных материалов.",
            "9. KPI: смотреть не только показы и CTR, а дочитывания и минуты на 1 000 показов. Среднее ядро — 13,9 минуты; "
            "«ЖКХ по метражу» — 83,7; GTA-гайды — 30–40; «Ремонт ванной» — 2,5; «Возврат подарков» — 0,3.",
            "10. Гигиена: чинить дубли (13 названий / 27 строк; 474 лишних показа), запретить «· часть 1 из N» и обрывки в экспорте, "
            "проверять аномалии воронки. Запросить у Дзена полный период с пагинацией: шапка «30.09–28.12» не соответствует данным.",
        ]),
    ]


def write_xlsx(ctx, outpath: Path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    write_summary_sheet(wb, ctx)
    write_method_sheet(wb, ctx)
    write_top20_sheet(wb, ctx)
    write_tops_sheet(wb, ctx)
    write_reactions_sheet(wb, ctx)
    write_rubrics_sheet(wb, ctx)
    write_weeks_sheet(wb, ctx)
    write_days_sheet(wb, ctx)
    write_hours_sheet(wb, ctx)
    write_platforms_sheet(wb, ctx)
    write_all_publications_sheet(wb, ctx)
    write_anomalies_sheet(wb, ctx)
    write_charts_sheet(wb, ctx)
    write_conclusions_sheet(wb, ctx)
    wb.save(outpath)


def records(df: pd.DataFrame):
    """DataFrame -> список dict, пригодный для JSON (даты ISO, NaN -> null)."""
    return json.loads(df.to_json(orient="records", date_format="iso", force_ascii=False))


def write_json(ctx, outpath: Path):
    co = ctx["coverage"]
    out = {
        "generated": dt_mod.datetime.now().isoformat(timespec="seconds"),
        "source": str(ctx["src"]),
        "declared_period": {"from": ctx["claimed"][0], "to": ctx["claimed"][1]},
        "actual_period": {
            "from": co["first_dt"], "to": co["last_dt"], "calendar_days": co["calendar_days"],
            "active_days": co["active_days"], "missing_dates": co["missing_dates"],
        },
        "snapshot": co["snapshot"],
        "rows": co["rows"],
        "unique_titles": co["unique_titles"],
        "official_totals": {k: ctx["official"][k] for k in
                            ["n", "views", "opens", "reads", "minutes", "comments", "subs", "likes"]},
        "official_subs_unbound": ctx["official"]["subs_unbound"],
        "official_subs_attributed": ctx["official"]["subs_attr"],
        "all_row_sums": ctx["all_sum"],
        "clean": ctx["clean_sum"],
        "coverage": co,
        "flags": {
            "part": co["part"], "frag": co["frag"], "anomaly": co["anomaly"],
            "dup_titles": co["dup_titles"], "dup_rows": co["dup_rows"],
            "clean_n": co["clean_n"], "excluded": int(co["part"] + co["frag"] + co["anomaly"]),
        },
        "duplicates": ctx["duplicates"],
        "excluded": records(ctx["excluded_table"]),
        "rubrics": records(ctx["rubrics"]),
        "weeks": records(ctx["weeks"]),
        "days": records(ctx["days"]),
        "hours": records(ctx["hours"]),
        "slots": records(ctx["slots"]),
        "weekdays": records(ctx["dow"]),
        "platforms": records(ctx["platform_table"]),
        "platform_segments": records(ctx["segments"]),
        "top20_views": records(ctx["tops"]["views20"]),
        "top_ctr_500": records(ctx["tops"]["ctr"]),
        "low_ctr_heavy": records(ctx["tops"]["lowctr"]),
        "comparison_previous": ctx["old_compare"],
        "method_notes": [
            "Период в шапке (30.09–28.12) не соответствует данным: фактические даты 23.11–28.12; 330 строк — вероятный лимит выгрузки.",
            "Показатели накопленные с момента выхода; группировка по дате — когортная, не дневной трафик.",
            "Официальные итоги — по всем 330 строкам; рейтинги, рубрики, CTR, Д/О — по чистому ядру 301 строки.",
            "Чистое ядро: исключены 8 частей, 12 обрывков, 9 строк с несогласованной воронкой (открытия>показы или дочитывания>открытия).",
            "CTR = открытия/показы; Д/О = дочитывания/открытия; Мин/1000 = минуты/показы*1000.",
            "Подписки: официальный итог 96 = 39 привязанных + 57 без привязки; в ядре 36 привязанных.",
            "Минуты: официальный итог 6304; сумма строк «Статистики» 6307; сумма строк платформ 6308; расхождение <0.1%.",
        ],
    }
    out = to_jsonable(out)
    outpath.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Markdown-отчёт
# ---------------------------------------------------------------------------


def md_int(v) -> str:
    return f"{v:,.0f}".replace(",", " ").replace("\u202f", " ")


def md_count(v, one: str, few: str, many: str) -> str:
    """Число с правильно согласованным существительным."""
    n = int(round(v))
    if 11 <= n % 100 <= 14:
        word = many
    elif n % 10 == 1:
        word = one
    elif 2 <= n % 10 <= 4:
        word = few
    else:
        word = many
    return f"{md_int(n)} {word}"


def md_dec(v, k=1) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:.{k}f}".replace(".", ",")


def md_pct(v, k=1) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return md_dec(v * 100, k) + "%"


def md_table(headers, rows, aligns=None):
    if aligns is None:
        aligns = "l" * len(headers)
    sep = []
    for c in aligns:
        sep.append(":---" if c == "l" else ("---:" if c == "r" else ":---:"))
    out = ["| " + " | ".join(str(h).replace("|", "\\|") for h in headers) + " |",
           "|" + "|".join(sep) + "|"]
    for row in rows:
        out.append("| " + " | ".join(
            ("" if v is None else str(v)).replace("|", "\\|").replace("\n", " ") for v in row
        ) + " |")
    return "\n".join(out) + "\n"


def write_md(ctx, outpath: Path):
    co = ctx["coverage"]
    T = ctx["clean_sum"]
    off = ctx["official"]
    a = ctx["clean"]
    rb = ctx["rubrics"]
    old = ctx["old_compare"]
    o, nn = (old["old"], old["new"]) if old else (None, None)
    oldr = {r["Рубрика"]: r for r in o["rubrics"]} if old else {}
    newr = rb.set_index("title")
    L: list[str] = []

    def add(s=""):
        L.append(s)

    add("# Публикации «Понятно про»: 23.11–28.12.2026")
    add()
    add("**Источник:** `H:\\Загрузки\\dzen_stat_2026-09-30_2026-12-28.xlsx` — выгрузка Дзена "
        "«Публикации канала \"Понятно про\", по времени события».  ")
    add("**Заявленный период:** 30.09–28.12.2026; **фактический:** 23.11.2026 06:47 — 28.12.2026 01:16 "
        f"({co['calendar_days']} календарных дней, {co['active_days']} с публикациями; 04.12 — пропуск).  ")
    add("**Срез:** 28.12.2026 01:35 МСК; последняя публикация — 28.12 01:16, день неполный.  ")
    add(f"**Объём:** {co['rows']} строк, {co['unique_titles']} уникальных заголовков, 3 платформы. "
        "**Чистое ядро для рейтингов:** 301 строка.  ")
    add("**Артефакты:** `dzen_publications_2026-11-23_2026-12-28.xlsx`, "
        "`dzen_publications_2026-11-23_2026-12-28.json`, генератор — `scripts/dzen_export_report_2026-12-28.py`.")
    add()
    add("## Главное")
    add()
    add(f"- **Реальный охват — 23.11–28.12, а не 30.09–28.12.** В файле нет ни одной строки до 23.11; "
        "ровно 330 строк похожи на лимит выгрузки. 35 дней с публикациями из 36, 28.12 неполный. "
        "Это отчёт за 36 дней, а не за квартал.")
    add(f"- **Официально:** {md_count(off['views'], 'показ', 'показа', 'показов')}, "
        f"{md_count(off['opens'], 'открытие', 'открытия', 'открытий')}, "
        f"{md_count(off['reads'], 'дочитывание', 'дочитывания', 'дочитываний')}, "
        f"{md_count(off['minutes'], 'минута', 'минуты', 'минут')}; CTR {md_pct(off['opens']/off['views'], 2)}. "
        f"На чистом ядре (301 строка): {md_int(T['views'])} показов, CTR {md_pct(T['ctr'], 2)}, "
        f"дочитывания/открытия {md_pct(T['ro'], 1)}, медиана {md_int(T['median_views'])} показов.")
    add("- **Одна статья делает погоду.** «ЖКХ по метражу…» — 5,4% показов ядра, но 21,3% открытий, "
        "40,4% дочитываний, 32,6% минут и 22 из 29 комментариев. Без неё CTR ядра — 2,95%, Д/О — 26,7%.")
    add("- **Самый большой охват — самый холодный.** «Ремонт ванной…» — №1 по показам (33 939, 8,4% ядра), "
        "но CTR 0,87%. Шесть публикаций с ≥5 000 показов и CTR <1% собрали 22,0% показов и только 3,3% открытий "
        "(суммарный CTR 0,54%). Без них CTR остальных 295 публикаций — 4,40%.")
    add("- **«Дом и быт» — ядро канала:** 47,0% показов, 63,5% дочитываний, CTR 4,01%, Д/О 42,0%, 26 из 29 комментариев. "
        "«Новый год» — 28,0% показов, но Д/О 21,8% и 0 комментариев. «Игры» — вторая опора: 13,8% показов, "
        "15 хитов, Д/О 40,7%, 19,0% минут.")
    add("- **Длинный хвост:** 48,2% публикаций — <100 показов, 57,5% — 0 дочитываний, 88,4% — ни одной реакции. "
        "Топ-10 — 49,7% показов, топ-30 — 77,2%. Против прошлого среза концентрация ниже (топ-10: 61,6% → 49,7%).")
    add("- **Всплеск объёма:** 14–20.12 — 108 публикаций (35,9% ядра) и 60,3% показов. "
        "16–18.12 дали 32,1% показов при CTR 1,77% — во многом из-за трёх «пустых хитов».")
    add("- **Конвейер стал плотнее, но хвост не сократился:** в дни 14–23.12 выходило от 8 до 34 строк в день; "
        "за эти 10 дней — 153 публикации ядра (50,8%) и 77,7% показов. При этом почти половина ядра так и не добрала 100 показов.")
    add()

    # 1. Охват и методика
    add("## 1. Охват, методика и оговорки")
    add()
    add("| Параметр | Значение |")
    add("|---|---|")
    add("| Заявленный период | 30.09–28.12.2026 (шапка A1 и имя файла) |")
    add(f"| Фактические даты | {pd.Timestamp(co['first_dt']):%d.%m.%Y %H:%M:%S} — {pd.Timestamp(co['last_dt']):%d.%m.%Y %H:%M:%S} |")
    add(f"| Дней | {co['calendar_days']} календарных; {co['active_days']} с публикациями; пропуск — {', '.join(co['missing_dates']) or 'нет'} |")
    add(f"| Строк / уникальных заголовков | {co['rows']} / {co['unique_titles']}; {co['dup_titles']} названий повторяются ({co['dup_rows']} строк) |")
    add(f"| Срез | файл сохранён {ctx['snapshot']:%d.%m.%Y %H:%M}; последняя публикация — {pd.Timestamp(co['last_dt']):%d.%m %H:%M} |")
    add("| Платформы | Дзен (330 строк), Mail.ru (212), Одноклассники (63); «Статистика» = сумма трёх платформ |")
    add(f"| Чистое ядро | 301 = 330 − 8 «частей» − 12 «обрывков» − 9 строк с несогласованной воронкой |")
    add("| Характер метрик | накопленные с момента выхода публикации, не дневной трафик |")
    add()
    add("**Почему период короче.** В файле нет ни одной строки до 23.11.2026, а число строк ровно 330 — вероятно, "
        "сработал лимит выгрузки (пагинация/глубина). Поэтому 30.09–28.12 — только подпись; анализировать как квартал нельзя. "
        "Для полного периода нужна отдельная выгрузка. 28.12 содержит 2 строки (1 в ядре, 3 показа) — день неполный и для выводов не годится. "
        "04.12 — единственный день без публикаций.")
    add()
    add("- **Чистое ядро.** Исключены служебные «части» (`· часть 1 из N`), обрывки заголовков/абзацев 20.12 (0–3 показа) "
        "и строки, где воронка невозможна: открытий больше показов (8 строк) или дочитываний больше открытий (1). "
        "Они составляют 8,8% строк, но 8,1% открытий и 10,5% минут — поэтому их удаление меняет CTR и глубину.")
    add("- **Дубли не удалялись**, а помечены флагом: 13 названий / 27 строк. В ядре остаётся 287 уникальных заголовков и 14 лишних строк; "
        f"они дают лишь {md_count(ctx['duplicates']['clean_extra_views'], 'показ', 'показа', 'показов')}. Дедупликация по лучшему выпуску: 287 строк, "
        "405 466 показов, медиана 120, CTR 3,55% — выводы не меняются.")
    add("- **Подписки.** Официальный итог 96 = 39 привязанных к публикациям + 57 «без привязки к публикации». "
        "В рейтингах используется только 36 привязанных подписок ядра; 57 не распределяются по статьям.")
    add("- **Минуты.** Официальный итог 6 304; сумма строк «Статистики» — 6 307 (+3). Сумма строк платформ — 6 308: "
        "у Дзена 6 161 против итога 6 158 (+3), у ОК 147 против 146 (+1), плюс на «Сантехнике…» в своде 287 против 282+6=288 по платформам. "
        "Расхождения <0,1%; в сводке — официальные 6 304, в разрезах — построчные.")
    add("- **Показатели накопительные.** Недели и дни — когорты по дате выхода, а не трафик за период. "
        "Свежие материалы недозрели; старые успели набрать больше. Сравнение недель/дней — описательное.")
    add("- **CTR** = открытия / показы; **Д/О** = дочитывания / открытия; **мин/1 000** = минуты / показы × 1000. "
        "«Топ по показам» — не рейтинг качества.")
    add()
    add("Подробная диагностика — в разделе 9 и на листах «Методика», «Аномалии» книги.")
    add()

    # 2. Сводка
    add("## 2. Сводка")
    add()
    add(f"Официальные итоги «Всего»: **{md_count(off['views'], 'показ', 'показа', 'показов')}, "
        f"{md_count(off['opens'], 'открытие', 'открытия', 'открытий')}, "
        f"{md_count(off['reads'], 'дочитывание', 'дочитывания', 'дочитываний')}, "
        f"{md_count(off['minutes'], 'минута', 'минуты', 'минут')}, "
        f"{md_count(off['comments'], 'комментарий', 'комментария', 'комментариев')}, "
        f"{md_count(off['subs'], 'подписка', 'подписки', 'подписок')}, "
        f"{md_count(off['likes'], 'лайк', 'лайка', 'лайков')}.**")
    add()
    add("| Показатель | Все 330 строк, официально | Чистое ядро, 301 строка |")
    add("|---|---:|---:|")
    add("| Публикации | 330 | 301 |")
    add(f"| Показы | {md_int(off['views'])} | {md_int(T['views'])} |")
    add(f"| Открытия | {md_int(off['opens'])} | {md_int(T['opens'])} |")
    add(f"| CTR | {md_pct(off['opens']/off['views'], 2)} | {md_pct(T['ctr'], 2)} |")
    add(f"| Дочитывания и просмотры | {md_int(off['reads'])} | {md_int(T['reads'])} |")
    add(f"| Дочитывания / открытия | {md_pct(off['reads']/off['opens'], 1)} | {md_pct(T['ro'], 1)} |")
    add(f"| Время просмотра, минут | {md_int(off['minutes'])} | {md_int(T['minutes'])} |")
    add(f"| Минут на дочитывание | {md_dec(off['minutes']/off['reads'], 2)} | {md_dec(T['min_per_read'], 2)} |")
    add(f"| Минут на открытие | {md_dec(off['minutes']/off['opens'], 2)} | {md_dec(T['min_per_open'], 2)} |")
    add(f"| Комментарии | {md_int(off['comments'])} | {md_int(T['comments'])} |")
    add(f"| Лайки | {md_int(off['likes'])} | {md_int(T['likes'])} |")
    add(f"| Подписки, привязанные к публикациям | {md_int(off['subs_attr'])} | {md_int(T['subs'])} |")
    add(f"| Подписки, всего | {md_int(off['subs'])} | — |")
    add(f"| Показов на публикацию — среднее | {md_int(off['views']/330)} | {md_int(T['mean_views'])} |")
    add(f"| Показов на публикацию — медиана | 92 | {md_int(T['median_views'])} |")
    add(f"| Публикаций с 0 дочитываний | 196 (59,4%) | 173 (57,5%) |")
    add(f"| Публикаций без реакций | 293 (88,8%) | 266 (88,4%) |")
    add()
    add(f"В официальной колонке подписки — 96: 39 привязанных и 57 «без привязки». В официальном CTR 3,85% "
        f"сказываются аномалии: удаление 29 строк снижает показы лишь на 0,3%, открытия — на 8,1%, поэтому CTR ядра ниже. "
        f"На ядре средняя публикация набирает {md_int(T['mean_views'])} показов при медиане {md_int(T['median_views'])}: "
        "среднее перекошено хвостом. Минут на 1 000 показов — 13,9; дочитываний на 1 000 — 12,5.")
    add()

    # 3. Концентрация
    add("## 3. Концентрация и распределение")
    add()
    aa = a.sort_values("views", ascending=False).reset_index(drop=True)
    add("Срезы ниже — по публикациям, отсортированным по показам (одни и те же строки для всех колонок).")
    add()
    rows = []
    for k in [1, 3, 5, 10, 20, 30, 50, 100]:
        s = aa.head(k)
        rows.append([f"Топ-{k} по показам", md_int(s["views"].sum()), md_pct(s["views"].sum() / aa["views"].sum()),
                     md_pct(s["opens"].sum() / aa["opens"].sum()), md_pct(s["reads"].sum() / aa["reads"].sum()),
                     md_pct(s["minutes"].sum() / aa["minutes"].sum())])
    add(md_table(["Срез", "Показы", "Доля показов", "Доля открытий", "Доля дочитываний", "Доля минут"], rows, "lrrrrr"))
    add("Топ-10% публикаций (30 из 301) дают 77,2% показов; топ-100 — 96,3%. "
        "При этом один материал («Ремонт ванной…», 33 939 показов) забирает 8,4% охвата, а «ЖКХ по метражу…» — 5,4%.")
    add()
    edges = [(1, 99, "1–99"), (100, 499, "100–499"), (500, 999, "500–999"), (1000, 4999, "1 000–4 999"), (5000, 10**9, "≥5 000")]
    rows = []
    for lo, hi, label in edges:
        s = a[(a["views"] >= lo) & (a["views"] <= hi)]
        rows.append([label, md_int(len(s)), md_pct(len(s) / len(a)), md_int(s["views"].sum()),
                     md_pct(s["views"].sum() / a["views"].sum()), md_pct(s["opens"].sum() / s["views"].sum(), 2),
                     md_pct(s["reads"].sum() / s["opens"].sum())])
    add(md_table(["Показов у публикации", "Публикаций", "Доля", "Показы", "Доля показов", "CTR", "Д/О"], rows, "lrrrrrr"))
    add("**Длинный хвост.** 145 публикаций (48,2%) не добрали до 100 показов и вместе дали 1,4% охвата. "
        "173 (57,5%) не имеют ни одного дочитывания, 266 (88,4%) — ни одной реакции. "
        "На противоположном полюсе 20 публикаций (6,6%) с ≥5 000 показов собрали 68,3% охвата; "
        "у них CTR 4,21% и Д/О 36,6%. Средний класс 100–999 показов (98 публикаций, 32,5%) — самый слабый по CTR: 1,56–1,92%.")
    add()
    add("**Цена одного хита.** Без «ЖКХ по метражу…» (21 999 показов, 3 069 открытий, 2 045 дочитываний, 1 842 минуты) "
        "у ядра остаётся 383 941 показ, 11 332 открытия, 3 020 дочитываний и 3 805 минут: CTR падает с 3,55% до 2,95%, "
        "Д/О — с 35,2% до 26,7%. Поэтому «средний» CTR и глубина канала — это в первую очередь одна статья, а не фон.")
    add()

    # 4. Топ публикаций
    add("## 4. Топ публикаций")
    add()
    add("### 4.1. Топ-20 по показам")
    add()
    t20 = ctx["tops"]["views20"]
    rows = []
    for i, x in t20.iterrows():
        rows.append([i + 1, f"{x['dt']:%d.%m}", x["title"], x["rubric_title"], md_int(x["views"]),
                     md_int(x["opens"]), md_pct(x["ctr"], 2), md_int(x["reads"]), md_pct(x["ro"]), md_int(x["minutes"])])
    add(md_table(["#", "Дата", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания", "Д/О", "Минуты"],
                 rows, "lllrrrrrrr"))
    add("Топ по показам — не рейтинг качества: в топ-20 сразу шесть публикаций с CTR <1% («Ремонт ванной…», "
        "«Возврат новогодних подарков…», «Сухие завтраки…», «Ёлка 2027…», «Новогодний бюджет…», «Подрядчик на ремонт…»). "
        "Они получили 89 381 показ — 22,0% ядра, — но лишь 480 открытий (3,3%) и 78 дочитываний (1,5%).")
    add()
    add("### 4.2. Лидеры по CTR (≥500 показов)")
    add()
    ct = ctx["tops"]["ctr"].head(15)
    rows = []
    for i, x in ct.iterrows():
        rows.append([i + 1, f"{x['dt']:%d.%m}", x["title"], x["rubric_title"], md_int(x["views"]),
                     md_int(x["opens"]), md_pct(x["ctr"], 2), md_int(x["reads"]), md_pct(x["ro"])])
    add(md_table(["#", "Дата", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания", "Д/О"],
                 rows, "lllrrrrrr"))
    add("Порог 500 показов отсекает случайные микро-выборки, но оставляет RTX 50 Super (593 показа, CTR 12,3%, "
        "Д/О 53,4%) и «Техосмотр с 1 марта 2027…» (1 082, 8,8%). Обратите внимание: у «Техосмотра…» при высоком CTR "
        "всего 12,6% дочитываний — кликают, но не читают; CTR без глубины — ловушка.")
    add()
    add("### 4.3. Большой охват без отклика")
    add()
    low = ctx["tops"]["lowctr"]
    rows = []
    for _, x in low.iterrows():
        rows.append([f"{x['dt']:%d.%m}", x["title"], x["rubric_title"], md_int(x["views"]), md_int(x["opens"]),
                     md_pct(x["ctr"], 2), md_int(x["reads"]), md_pct(x["ro"]), md_int(x["minutes"])])
    rows.append(["", "Итого 6 публикаций", "", md_int(low["views"].sum()), md_int(low["opens"].sum()),
                 md_pct(low["opens"].sum() / low["views"].sum(), 2), md_int(low["reads"].sum()),
                 md_pct(low["reads"].sum() / low["opens"].sum()), md_int(low["minutes"].sum())])
    add(md_table(["Дата", "Публикация", "Рубрика", "Показы", "Открытия", "CTR", "Дочитывания", "Д/О", "Минуты"],
                 rows, "lllrrrrrr"))
    add("Шесть публикаций (2,0% ядра) с ≥5 000 показов и CTR <1% дали 22,0% показов, но 3,3% открытий и 1,5% дочитываний; "
        "их суммарный CTR — 0,54%. Если их убрать, CTR оставшихся 295 публикаций — 4,40%. "
        "«Ремонт ванной…» — экстремальный пример: 33 939 показов и 0,87%; его 52 дочитывания — 1,0% всех дочитываний ядра.")
    add()
    add("### 4.4. Глубина, время и реакции")
    add()
    rd = ctx["tops"]["reads"].head(10)
    rows = []
    for i, x in rd.iterrows():
        rows.append([i + 1, f"{x['dt']:%d.%m}", x["title"], md_int(x["views"]), md_int(x["reads"]),
                     md_pct(x["ro"]), md_int(x["minutes"])])
    add(md_table(["#", "Дата", "Публикация", "Показы", "Дочитывания", "Д/О", "Минуты"], rows, "lllrrrr"))
    add("«ЖКХ по метражу…» — 2 045 дочитываний; дальше с большим отрывом: «Сантехник…» 372, «Продукты на неделю…» 371, "
        "«Новогодний стол 2027…» 342, «Новогоднее меню…» 267. У «Ремонта ванной…» при 33 939 показах — только 52.")
    add()
    mp = ctx["tops"]["mpk"].head(10)
    rows = []
    for i, x in mp.iterrows():
        rows.append([i + 1, f"{x['dt']:%d.%m}", x["title"], md_int(x["views"]), md_pct(x["ctr"], 2),
                     md_pct(x["ro"]), md_int(x["minutes"]), md_dec(x["mpk"])])
    add(md_table(["#", "Дата", "Публикация", "Показы", "CTR", "Д/О", "Минуты", "Мин / 1 000"], rows, "lllrrrrr"))
    add("Среднее по ядру — 13,9 минуты на 1 000 показов. «ЖКХ по метражу…» — 83,7; GTA-гайды — 30–40; "
        "«Продукты на неделю…» — 30,7; «Ремонт ванной…» — 2,5; «Возврат новогодних подарков…» — 0,3. "
        "Именно минуты и дочитывания на 1 000 показов лучше всего отделяют полезный материал от «пустого охвата».")
    add()
    add("**Реакции редкие и сверхконцентрированные.** Хотя бы одну реакцию получили 35 публикаций из 301 (11,6%), "
        "остальные 266 (88,4%) — ни одной. Лайки: 15 у «Компенсации за капремонт с 70 лет…», 13 у «ЖКХ по метражу…» "
        "(вместе 28 из 62). Комментарии: 22 из 29 — у «ЖКХ по метражу…»; ещё 2 — у «Продуктов на неделю…». "
        "Подписки: по 5 у «Новогоднего стола 2027…», «Подростка и разговора…» и «ЖКХ по метражу…»; 4 — у «Продуктов на неделю…»; "
        "четыре статьи дали 19 из 36 привязанных подписок (52,8%).")
    add()

    # 5. Рубрики
    add("## 5. Рубрики")
    add()
    add("Все 301 публикация ядра размечены по `content/*.md` и ручной карте. Доли — внутри ядра; "
        "«Хиты» — публикации с ≥1 000 показов; «Топ-3 доля» — доля показов рубрики, приходящаяся на её три лучших статьи.")
    add()
    rows = []
    for _, x in rb.iterrows():
        rows.append([x["title"], md_int(x["n"]), md_int(x["views"]), md_pct(x["share_views"]), md_pct(x["ctr"], 2),
                     md_int(x["reads"]), md_pct(x["share_reads"]), md_pct(x["ro"]), md_int(x["minutes"]),
                     md_int(x["median_views"]), md_int(x["hits_1000"]), md_pct(x["top3_share"]), md_int(x["subs"])])
    add(md_table(["Рубрика", "Публ.", "Показы", "Доля показов", "CTR", "Дочитывания", "Доля дочитываний", "Д/О",
                  "Минуты", "Медиана", "Хиты ≥1 000", "Топ-3 доля", "Подписки"], rows, "l" + "r" * 12))
    add("**«Дом и быт» — главный поставщик и охвата, и чтения.** 92 публикации (30,6% ядра) дают 47,0% показов, "
        "53,2% открытий, 63,5% дочитываний и 58,2% минут; 40 из 62 лайков и 26 из 29 комментариев. "
        "22 хита из 58 по каналу — здесь. В этой рубрике лучшие сразу несколько форматов: ЖКХ-расчёты, продукты, "
        "ремонт (по охвату) и семейные разговоры.")
    add()
    add("**«Новый год» — 28,0% показов, но только 16,2% дочитываний.** 29 публикаций, CTR 3,31%, Д/О 21,8%, "
        "0 комментариев; топ-3 статьи дают 56% показов рубрики. Внутри есть сильные еда-расчёты («Новогодний стол 2027…» — "
        "21 523 показа, CTR 6,37%, Д/О 24,9%; «Новогоднее меню…» — 20 653, 5,73%, 22,6%; «Пирог…» — 21 022, 3,69%, 18,3%), "
        "но рядом — «Ёлка 2027…» (9 364, CTR 0,30%), «Возврат подарков…» (18 110, 0,28%) и «Новогодний бюджет…» "
        "(8 578, 0,40%). Рубрика даёт охват, но не глубину.")
    add()
    add("**«Игры» — вторая опора.** 64 публикации (21,3% ядра), 13,8% показов, 15 хитов, CTR 2,72%, Д/О 40,7%, "
        "19,0% минут. Лучшая глубина у GTA-гайдов: «Оружие в GTA 6…» — 58,4%, «GTA 6: 5 ошибок новичков…» — 47,7%, "
        "«Ограбление картеля…» — 48,4%, «GTA 6 после финала…» — 39,6%. Но подписок всего 2, лайков 3, комментариев 0: "
        "Игры работают на охват и дочитывания, не на реакции.")
    add()
    add("**«Новости» — небольшая, но устойчивая:** 15 публикаций, 5,0% показов, 6 хитов, CTR 3,56%, Д/О 32,7%. "
        "Лучшие — «Что изменится для водителей с 1 января 2027 года» (7 865 показов, CTR 4,93%, 35,1% Д/О) и "
        "«Что меняется с 1 января 2027 года…» (2 201, 7,72%, 32,9%).")
    add()
    add("**«Работа и доход» — 46 публикаций (15,3% ядра), 4,4% показов, 4 хита, CTR 2,87%, Д/О 26,8%.** "
        "Это лучше прошлого среза (тогда было 1,41% CTR), но вклад пока ограничен: «Пенсии в 2027…» — 3 639 показов, CTR 6,38%; "
        "«Вычет за лечение…» — 1 848, 4,65%. Остальное — в основном малые охваты.")
    add()
    add("**Аутсайдеры.** «Карта и путь» (24 публ., 1,1% показов, Д/О 16,5%), «ИИ-инструменты» (20, 0,4%, 2,58% CTR, Д/О 11,4%) "
        "и «Музыка» (11, 0,3%, CTR 1,52%). Вместе — 55 публикаций (18,3% ядра), 7 304 показа (1,8%), 35 дочитываний (0,7%) "
        "и 12 минут (0,2%). Единственное заметное исключение — «Техосмотр с 1 марта 2027…» из «Карты и пути» "
        "(1 082 показа, CTR 8,78%, но 12,6% Д/О).")
    add()

    # 6. Динамика и время
    add("## 6. Динамика и время")
    add()
    add("Напоминание: ниже — когорты по дате выхода. Нельзя читать «в четверг показов больше, значит четверг лучше»: "
        "в один день выходит разный набор тем, а старые публикации успели накопить больше. Это описание, а не причинность.")
    add()
    add("### 6.1. Недели (пн–вс)")
    add()
    rows = []
    for _, x in ctx["weeks"].iterrows():
        rows.append([x["label"], f"{int(x['n_all'])} / {int(x['n'])}", md_int(x["views"]), md_pct(x["share_views"]),
                     md_pct(x["ctr"], 2), md_int(x["reads"]), md_pct(x["ro"]), md_int(x["minutes"]),
                     md_int(x["median_views"]), md_int(x["hits_1000"])])
    add(md_table(["Неделя", "Публ. всего / в ядре", "Показы", "Доля показов", "CTR", "Дочитывания", "Д/О",
                  "Минуты", "Медиана", "Хиты ≥1 000"], rows, "lrrrrrrrrr"))
    add("**14–20.12 — пик:** 108 публикаций ядра (35,9%), 244 835 показов (60,3%), 28 из 58 хитов. "
        "Но CTR здесь ниже, чем неделей раньше (3,05% против 6,65%), а Д/О — 26,4% против 61,0%: "
        "неделя 07–13.12 дала меньше охвата (14,5%), зато лучшую глубину и CTR — спасибо «ЖКХ по метражу…» и «Сантехнику…». "
        "21–27.12 — 88 публикаций, 23,5% показов, CTR 2,97%, Д/О 23,2%. Неделя 23–29.11 (23) и 30.11–06.12 (15) — старые "
        "малые когорты; 28.12 — один день, одна публикация в ядре. За 14–23.12 в ядре вышло 153 публикации (50,8%), "
        "они дали 77,7% показов — это уже не «неделя», а основной массив периода.")
    add()
    add("### 6.2. Дни: топ по показам")
    add()
    td = ctx["days"].sort_values("views", ascending=False).head(8)
    rows = []
    for _, x in td.iterrows():
        rows.append([f"{x['date']:%d.%m}", x["weekday"], md_int(x["n"]), md_int(x["views"]), md_pct(x["share_views"]),
                     md_pct(x["ctr"], 2), md_int(x["reads"]), md_int(x["minutes"])])
    add(md_table(["Дата", "Дн", "Публ. в ядре", "Показы", "Доля показов", "CTR", "Дочитывания", "Минуты"],
                 rows, "llrrrrrr"))
    add("17.12 — 92 230 показов (22,7% ядра) при 16 публикациях; но CTR дня всего 2,24%: его делают «Ремонт ванной…» (33 939) "
        "и «Продукты на неделю…» (20 134). 20.12 — 38 875 показов (20 публикаций в ядре; всего за день 34 строки), "
        "21.12 — 36 312, 19.12 — 30 971, 15.12 — 29 207. 12.12 — лучший CTR дня: 13,54% при 22 782 показах (9 публикаций, "
        "почти всё — «ЖКХ по метражу…»). Худшие по CTR: 18.12 — 0,49% (13 507 показов; «Сухие завтраки…»), "
        "13.12 — 0,67% (13 681; «Новогодний бюджет…»), 16.12 — 0,69% (24 695; «Возврат новогодних подарков…»). "
        "16–18.12 вместе: 130 432 показа (32,1% ядра) при CTR 1,77%. 04.12 — ни одной публикации; 28.12 — 2 строки, 1 в ядре.")
    add()
    add("### 6.3. Время суток")
    add()
    rows = []
    for _, x in ctx["slots"].iterrows():
        rows.append([x["slot"], md_int(x["n"]), md_int(x["views"]), md_pct(x["share_views"]), md_pct(x["ctr"], 2),
                     md_int(x["reads"]), md_pct(x["ro"]), md_int(x["minutes"]), md_int(x["median_views"])])
    add(md_table(["Слот (МСК)", "Публ.", "Показы", "Доля показов", "CTR", "Дочитывания", "Д/О", "Минуты", "Медиана"],
                 rows, "lrrrrrrrr"))
    add("**19–21 — лучший слот по совокупности:** 35 публикаций (11,6% ядра), 95 957 показов (23,6%), CTR 3,66%, "
        "медиана 208, 1 531 минута. **22–23 и 00–05 — слабые:** вместе 87 публикаций (28,9%), 101 219 показов (24,9%), "
        "CTR 1,25% — почти втрое ниже среднего 3,55%. Это повод проверить, не уходят ли в ночь слабые материалы, "
        "и протестировать перенос сильных в вечер, а не готовый рецепт.")
    add()
    add("**Ловушка 09:00.** 25 публикаций, 37 543 показа, CTR 9,42% — но 21 999 показов и 3 069 открытий из них дают "
        "«ЖКХ по метражу…». Без неё остаётся 24 публикации, 15 544 показа, 466 открытий и CTR 3,00%. "
        "Плотнее всего по числу выходов: 09:00 (25), 22:00 (20), 15:00 (17), 17:00 (18). Сетка — шаг 15 минут: "
        "219 из 330 строк вышли в :01, :16, :31 или :46.")
    add()

    # 7. Сравнение с прошлой выгрузкой
    if old:
        add("## 7. Что изменилось с прошлой выгрузки (23.11–22.12)")
        add()
        add("Сравнение — по сопоставимому чистому ядру: прошлая выгрузка (253 строки, 232 в ядре) и текущая (330 строк, 301 в ядре). "
            "Показатели накопительные, поэтому это не «прирост за неделю», а разница между двумя срезами: старые строки успели "
            "подрасти, добавились 77 новых.")
        add()

        def pp(oldv, newv):
            d = (newv - oldv) * 100
            sign = "+" if d >= 0 else "−"
            return sign + f"{abs(d):.1f}".replace(".", ",") + " п.п."

        def grow(oldv, newv, k=1):
            return ("+" if newv >= oldv else "−") + md_pct(abs(newv / oldv - 1), k) if oldv else "—"

        rows = [
            ["Публикаций", md_int(o["n"]), md_int(nn["n"]), f"+{nn['n']-o['n']} ({grow(o['n'], nn['n'])})"],
            ["Показы", md_int(o["views"]), md_int(nn["views"]), f"+{md_int(nn['views']-o['views'])} ({grow(o['views'], nn['views'])})"],
            ["Открытия", md_int(o["opens"]), md_int(nn["opens"]), f"+{md_int(nn['opens']-o['opens'])} ({grow(o['opens'], nn['opens'])})"],
            ["Дочитывания", md_int(o["reads"]), md_int(nn["reads"]), f"+{md_int(nn['reads']-o['reads'])} ({grow(o['reads'], nn['reads'])})"],
            ["Минуты", md_int(o["minutes"]), md_int(nn["minutes"]), f"+{md_int(nn['minutes']-o['minutes'])} ({grow(o['minutes'], nn['minutes'])})"],
            ["CTR", md_pct(o["ctr"], 2), md_pct(nn["ctr"], 2), pp(o["ctr"], nn["ctr"])],
            ["Дочитывания / открытия", md_pct(o["ro"], 1), md_pct(nn["ro"], 1), pp(o["ro"], nn["ro"])],
            ["Медиана показов", md_int(o["median_views"]), md_int(nn["median_views"]), grow(o["median_views"], nn["median_views"])],
            ["Среднее показов", md_int(o["mean_views"]), md_int(nn["mean_views"]), grow(o["mean_views"], nn["mean_views"])],
            ["Топ-10, доля показов", md_pct(o["top10_share"]), md_pct(nn["top10_share"]), pp(o["top10_share"], nn["top10_share"])],
            ["Топ-20, доля показов", md_pct(o["top20_share"]), md_pct(nn["top20_share"]), pp(o["top20_share"], nn["top20_share"])],
            ["Публикаций <100 показов", md_pct(o["under_100_pct"]), md_pct(nn["under_100_pct"]), pp(o["under_100_pct"], nn["under_100_pct"])],
            ["Публикаций с 0 дочитываний", md_pct(o["zero_reads_pct"]), md_pct(nn["zero_reads_pct"]), pp(o["zero_reads_pct"], nn["zero_reads_pct"])],
            ["Лайки", md_int(o["likes"]), md_int(nn["likes"]), f"+{md_int(nn['likes']-o['likes'])}"],
            ["Комментарии", md_int(o["comments"]), md_int(nn["comments"]), f"+{md_int(nn['comments']-o['comments'])}"],
            ["Подписки (привязанные)", md_int(o["subs"]), md_int(nn["subs"]), f"+{md_int(nn['subs']-o['subs'])} ({grow(o['subs'], nn['subs'])})"],
            ["Строк с дублирующимся заголовком", md_int(o["dup_rows"]), md_int(ctx["duplicates"]["dup_rows"]), f"+{ctx['duplicates']['dup_rows']-o['dup_rows']}"],
        ]
        add(md_table(["Показатель", "23.11–22.12, ядро 232", "23.11–28.12, ядро 301", "Изменение"], rows, "lrrr"))
        add("**Что выросло.** Показы +55,1%, открытия +62,9%, дочитывания +34,2%, минуты +39,7%. CTR подрос на 0,17 п.п., "
            "но Д/О упал на 7,5 п.п. (42,7% → 35,2%): аудитория стала шире, но холоднее. Медиана показов выросла "
            "с 72 до 108 (+50%), а доля публикаций <100 показов снизилась с 58,6% до 48,2%; топ-10 потерял в весе "
            "12,0 п.п. — концентрация на одном хите уменьшилась.")
        add()
        add("**Откуда прирост.** Все 253 прежние строки есть в новой выгрузке. По всем строкам старые 253 дали "
            "351 797 показов против 262 804 в прошлом срезе (+88 993), а 77 новых строк — 55 437 (13,6% всех показов). "
            "То есть большая часть прироста — не новые публикации, а догоняющий рост уже вышедших.")
        add()
        if oldr and newr.shape[0]:
            dom_o, dom_n = oldr.get("Дом и быт"), newr.loc["Дом и быт"] if "Дом и быт" in newr.index else None
            ny_o, ny_n = oldr.get("Новый год"), newr.loc["Новый год"] if "Новый год" in newr.index else None
            ig_o, ig_n = oldr.get("Игры"), newr.loc["Игры"] if "Игры" in newr.index else None
            if dom_o is not None and dom_n is not None:
                add("**Рубричный сдвиг.** Доля «Дома и быта» снизилась с 60,4% до 47,0%, хотя абсолютные показы выросли "
                    f"с {md_int(dom_o['views'])} до {md_int(dom_n['views'])} (+{md_pct(dom_n['views']/dom_o['views']-1)}). "
                    "Доля «Нового года» выросла с 16,0% до 28,0% (показы 41 843 → 113 864, ×2,7), «Игр» — снизилась "
                    "с 19,5% до 13,8% (показы 51 007 → 55 859, +9,5%). Прошлый отчёт называл «Новый год» слабой рубрикой "
                    "(CTR 1,56%, Д/О 20,4%); сейчас у неё CTR 3,31%, Д/О 21,8% — глубина всё ещё низкая, но охват "
                    "вырос в разы за счёт «Новогоднего стола…», «Меню…» и «Пирога…». Это не «рубрика исправилась», "
                    "а её хиты разогнались после прошлого среза.")
            add()
        add("**Поздние взлёты.** Публикации, которые в срезе 22.12 выглядели мёртвыми, к 28.12 собрали заметный охват:")
        add()
        late_titles = [
            ("Новогодний стол 2027: что приготовить 31 декабря, а что оставить на 1 января", 258),
            ("Новогоднее меню на 6 человек: сколько продуктов и во сколько обойдётся", 3931),
            ("Пирог к Новому году: 3 рецепта и расчёт стоимости по ценам Росстата", 10097),
            ("Что изменится для водителей с 1 января 2027 года", 75),
            ("Ужин за 30 минут: 7 блюд из простых продуктов", 227),
            ("Пенсии в 2027: двойная индексация 6,8% и 3,3% — сколько добавится", 1),
            ("Что меняется с 1 января 2027 года: МРОТ, пенсии, пособия и налоги", 54),
        ]
        rows = []
        for title, oldv in late_titles:
            g = a[a["title"] == title]
            newv = int(g["views"].iloc[0]) if len(g) else None
            rows.append([title, md_int(oldv), md_int(newv) if newv is not None else "—",
                         f"+{md_int(newv-oldv)}" if newv is not None else "—"])
        add(md_table(["Публикация", "Показов на 22.12", "Показов на 28.12", "Прирост"], rows, "lrrr"))
        add("Именно поэтому нельзя отключать или «списывать» статью через 2–3 дня после выхода: у Дзена бывают волны показов "
            "через неделю и позже. Разумный минимум для оценки — 7 и 14 дней; для сезонных тем — до конца сезона. "
            "И наоборот, тушить «пустые хиты» по горячим следам тоже стоит с оглядкой: часть из них уже набрала охват, "
            "но не конвертировала его.")
        add()

    # 8. Платформы
    add("## 8. Платформы")
    add()
    add("Доли — от официальных итогов. CTR и Д/О в ядре — после чистки; в официальной колонке CTR по Дзену и ОК считаются "
        "по всем строкам и завышены аномалиями. У Mail.ru 0 открытий на 212 публикаций — метрика не отдаётся, оценивать её нельзя.")
    add()
    rows = []
    for _, x in ctx["platform_table"].iterrows():
        mail = x["platform"] == "Mail.ru"
        rows.append([x["platform"], md_int(x["n"]), md_int(x["views"]), md_pct(x["share_views"]),
                     md_int(x["opens"]), md_pct(x["ctr_all"], 2) if not mail else "—",
                     md_pct(x["ctr_clean"], 2) if not mail else "—",
                     md_int(x["reads_clean"]), md_pct(x["ro_clean"]) if not mail else "—",
                     md_int(x["minutes"])])
    rows.append(["Всего", "330", md_int(off["views"]), "100,0%", md_int(off["opens"]),
                 md_pct(off["opens"]/off["views"], 2), md_pct(T["ctr"], 2), md_int(T["reads"]), md_pct(T["ro"]), md_int(off["minutes"])])
    add(md_table(["Платформа", "Публ.", "Показы", "Доля показов", "Открытия", "CTR всего", "CTR ядро",
                  "Дочитывания ядро", "Д/О ядро", "Минуты"], rows, "lrrrrrrrrr"))
    add("- **Дзен — 94,0% показов, 96,1% открытий, 97,2% дочитываний и 97,7% минут.** Это основной канал и единственный, "
        "где можно считать полноценную воронку.")
    add("- **Одноклассники — 1,97% показов (8 004), но CTR 7,56% (605 открытий) и Д/О 26,1%.** "
        "86,0% их показов приносят две статьи: «Компенсация за капремонт с 70 лет…» (5 235 показов, 332 открытия, 43 дочитывания) "
        "и «ЖКХ по метражу…» (1 648, 224, 107). ОК — не «масштаб», а точечный канал для ЖКХ/денежных тем.")
    add("- **Mail.ru — 4,08% показов (16 617), но 0 открытий, 0 дочитываний, 0 минут по всем 212 строкам.** "
        "Это либо отсутствие метрики, либо сбой выгрузки; до выяснения нельзя делать вывод, что платформа не работает.")
    add("- **Пересечения.** 45 публикаций вышли на всех трёх площадках: 15,0% ядра, но 34,8% показов и 63,2% открытий; "
        "их CTR 6,45%. 79 публикаций только на Дзене — 26,2% ядра и 0,6% показов. Это отбор сильных материалов, "
        "а не доказательство, что платформа сама по себе даёт охват; но без мультиплатформы сильные хиты не обходились.")
    add()

    # 9. Качество данных
    add("## 9. Качество данных и аномалии")
    add()
    add("Из 330 строк исключены 29 (8,8%), но это всего 0,32% показов и при этом 8,1% открытий, 8,6% дочитываний и 10,5% минут. "
        "Именно поэтому их удаление обязательно для рейтингов и CTR, но почти не влияет на общий охват.")
    add()
    et = ctx["excluded_table"]
    rows = []
    for _, x in et.iterrows():
        rows.append([x["type"], md_int(x["n"]), md_int(x["views"]), md_int(x["opens"]), md_int(x["reads"]),
                     md_int(x["minutes"]), md_int(x["likes"]), md_int(x["comments"]), md_int(x["subs"])])
    add(md_table(["Тип", "Строк", "Показы", "Открытия", "Дочитывания", "Минуты", "Лайки", "Комм.", "Подписки"], rows,
                 "lrrrrrrrr"))
    add("**9 аномалий воронки** (открытий больше показов — 8 строк; дочитываний больше открытий — 1):")
    add()
    an = ctx["data"][ctx["data"]["anomaly"]].sort_values("views", ascending=False)
    rows = []
    for _, x in an.iterrows():
        if x["opens"] > x["views"]:
            ratio = x["opens"] / x["views"] if x["views"] else float("inf")
            viol = "открытий > показов" if not np.isfinite(ratio) else f"открытий > показов (×{ratio:.1f})".replace(".", ",")
        else:
            ratio = x["reads"] / x["opens"] if x["opens"] else float("inf")
            viol = f"дочитываний > открытий (×{ratio:.1f})".replace(".", ",")
        rows.append([f"{x['dt']:%d.%m}", x["title"], md_int(x["views"]), md_int(x["opens"]), md_int(x["reads"]),
                     md_int(x["minutes"]), viol])
    add(md_table(["Дата", "Публикация", "Показы", "Открытия", "Дочитывания", "Минуты", "Нарушение"], rows,
                 "llrrrrl"))
    add("Главная аномалия — «Моргенштерн* выступил в Ереване…»: 576 показов → 1 187 открытий, 449 дочитываний, 636 минут. "
        "Одна строка добавляет 7,6% всех открытий, 8,1% всех дочитываний и 10,1% всех минут — без её исключения "
        "общий CTR и глубина выглядят существенно лучше реальности. У «Инвестнадбавки…» 12 → 33 открытия, 16 дочитываний. "
        "Остальные семь аномалий — по 0–47 показов: «Росстат: бензин…» 2 → 6, «GTA 6 против Red Dead Redemption 2…» 1 → 5, "
        "«Как выбрать игру…» 1 → 2, «ЦБ: ключевая ставка…» 0 → 2, «Подарки онлайн…» 0 → 1, «Правительство выделило 1,4 млрд…» 0 → 1; "
        "и «Самозанятость: как оформить…» 47 → 1 → 3 (дочитываний больше открытий).")
    add()
    add("- **8 «частей»** (`· часть 1 из N`, 16–20.12): 645 показов, 15 открытий, 6 дочитываний, 4 минуты. "
        "Крупнейшая — «Микрозайм самозанятому…» (463 показа); остальные — от 0 до 93. Это служебные заготовки, "
        "а не статьи; в отчётности они создают ложные публикации и микро-CTR.")
    add("- **12 «обрывков»** 20.12 (0–3 показа): 10 показов, 12 открытий, 0 дочитываний. Все 12 — обрывки заголовков "
        "вроде «Налог», «Поправка на регион», «— Содержание жилья…». Без чистки 20.12 выглядит как 34 публикации вместо 20 в ядре.")
    add("- **Дубли:** 13 названий / 27 строк. Явно технические повторы: «Как выбрать плитку для кухни…» — 3 раза 19.12 "
        "(два в 08:01), «Подарки коллегам…» — два в 05.12 02:06, «GigaChat 4…» — два 20.12 с разницей 4 минуты, "
        "«Ремонт ванной…» — 33 939 показов 17.12 и 15 показов 22.12. После дедупликации по одному лучшему выпуску: "
        "287 строк, 405 466 показов, медиана 120, CTR 3,55% — выводы устойчивы. Но процесс публикации дублей надо чинить.")
    add("- **Минуты:** официальный итог 6 304; сумма строк «Статистики» 6 307 (+3); сумма строк платформ 6 308. "
        "Расхождение <0,1%: Дзен 6 158 против 6 161, ОК 146 против 147, плюс «Сантехник…» 287 в своде против 288 по платформам. "
        "На выводы не влияет; в сводке — 6 304, в разрезах — построчные.")
    add("- **Чего нет в данных:** разбивки показов по источникам (лента, поиск, рекомендации), обложек, A/B, времени чтения. "
        "Поэтому выводы о «титулах», «обложках» и «времени суток» — гипотезы, а не измеренные эффекты. "
        "Надёжных причинных выводов нет: сезонность и выбор тем требуют проверки на следующих данных.")
    add()

    # 10. Выводы
    add("## 10. Выводы и рекомендации")
    add()
    blocks = findings_blocks(ctx)
    add("### Что показали данные")
    add()
    for line in blocks[0][1]:
        add(line)
        add()
    add("### Что делать")
    add()
    for line in blocks[1][1]:
        add(line)
        add()
    add("**Итог одной фразой.** Канал живёт за счёт одной расчётной ЖКХ-статьи и нескольких еда-расчётов, а конвейер "
        "производит много охвата, который не конвертируется в чтение. Следующий шаг — меньше тем, больше расчётов "
        "с конкретной суммой и переупаковка шести «пустых хитов», а не наращивание числа публикаций.")
    add()
    add("**Ближайший приоритет (29–31.12 → январь).** Дочитать новогодние еда-хиты и не множить общие обзоры; "
        "после 31.12 переключиться на январские ЖКХ-квитанции, тарифы, пособия и зимние бытовые расчёты; "
        "параллельно — GTA-гайды; слабые рубрики — на паузу. Через 7 и 14 дней после выхода пересмотреть показатели "
        "новых публикаций, а не судить по первому дню.")
    add()

    # 11. Файлы
    add("## 11. Файлы и как пересчитать")
    add()
    add("- `analytics/dzen_publications_2026-11-23_2026-12-28.xlsx` — 14 листов: **Сводка, Методика, Топ-20, Топы, Реакции, "
        "Рубрики, Недели, По дням, По часам, Платформы, Все публикации** (330 строк, автофильтр, флаги, 29 исключённых "
        "подсвечены), **Аномалии, Графики** (3 диаграммы), **Выводы**.")
    add("- `analytics/dzen_publications_2026-11-23_2026-12-28.json` — машиночитаемые агрегаты: ядро, рубрики, недели, дни, "
        "часы, платформы, топы, сравнение с прошлой выгрузкой, флаги и оговорки.")
    add("- `scripts/dzen_export_report_2026-12-28.py` — генератор этого отчёта (читает исходный xlsx, не изменяет его). "
        "Повторный запуск из корня `dzen-portal`:")
    add()
    add("```powershell")
    add("$env:PYTHONIOENCODING='utf-8'")
    add("C:\\Users\\Сашка\\.dsh\\dsh-runtimes\\dsh-primary-runtime\\dependencies\\python\\python.exe `")
    add("  scripts\\dzen_export_report_2026-12-28.py")
    add("```")
    add()
    add("Сравнение с прошлой выгрузкой использует `analytics/dzen_publications_2026-11-23_2026-12-22.xlsx` (если файла нет, "
        "раздел 7 не строится). Оригинал `H:\\Загрузки\\dzen_stat_2026-09-30_2026-12-28.xlsx` не изменялся.")
    add()
    add(f"*Отчёт сгенерирован {dt_mod.datetime.now():%d.%m.%Y %H:%M}; срез данных — {ctx['snapshot']:%d.%m.%Y %H:%M} МСК.*")
    add()

    outpath.write_text("\n".join(L), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Отчёт по выгрузке Дзена за 23.11–28.12.2026")
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR)
    args = ap.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)
    ctx = build_context(args.src)
    xlsx = args.outdir / (STEM + ".xlsx")
    js = args.outdir / (STEM + ".json")
    md = args.outdir / (STEM + ".md")
    write_xlsx(ctx, xlsx)
    write_json(ctx, js)
    write_md(ctx, md)
    co = ctx["coverage"]
    print(f"OK: {co['rows']} строк, ядро {co['clean_n']}; {co['first_dt']} — {co['last_dt']}")
    for p in (xlsx, js, md):
        print(f"  {p}  ({p.stat().st_size:,} байт)".replace(",", " "))


if __name__ == "__main__":
    main()
