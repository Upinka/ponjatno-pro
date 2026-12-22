# -*- coding: utf-8 -*-
r"""Разбор выгрузки Дзена «Публикации канала … по времени событий» → xlsx + json.

Запуск:
    python scripts/dzen_export_report.py "H:\Загрузки\dzen_stat_2026-11-23_2026-12-22.xlsx"
Пишет рядом с analytics/:
    dzen_publications_<from>_<to>.xlsx  — листы Сводка, Топ-20, Рубрики, По дням,
                                          По часам, Платформы, Все публикации, Аномалии, Графики
    dzen_publications_<from>_<to>.json  — те же агрегаты в JSON

Методика:
  * «Показы», «Открытия», «Дочитывания и просмотры», «Время просмотра» — из листа «Статистика».
  * CTR = открытия / показы; Дочит./откр. = дочитывания / открытия.
  * Для рейтингов и рубрик берётся «чистое ядро» (clean): без строк «… · часть 1 из N»,
    без обрывков заголовков от 20.12 (показы ≤ 3) и без аномальной строки «Моргенштерн…»
    (574 показа при 1 087 открытиях — открытий больше, чем показов).
  * Рубрика — через карту проекта (content/*.md: title → рубрика) + ручная карта для
    заголовков, которых нет в content/ (в основном части и обрывки).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import statistics as st
import sys

import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import dzen_stats as ds  # noqa: E402

DEFAULT_SRC = pathlib.Path(r"H:\Загрузки\dzen_stat_2026-11-23_2026-12-22.xlsx")

RUBRIC_TITLES = {
    "dom-i-byt": "Дом и быт", "igry": "Игры", "rabota-i-dohod": "Работа и доход",
    "karta-i-put": "Карта и путь", "novyj-god": "Новый год", "ii-instrumenty": "ИИ-инструменты",
    "novosti": "Новости", "muzyka": "Музыка", "?": "Без рубрики",
}

# Ручная карта: заголовки, которые не находятся в content/*.md (части, обрывки, переименования).
MANUAL = {
    "26 ноября 2026 года «Сбер» на конференции AI Journey представил GigaChat 4 и компактную GigaChat 4 37B": "ii-instrumenty",
    "RTX 50 Super отменили: что будет с ценами на видеокарты в 2027": "igry",
    "Средняя зарплата по стране и ваша ставка — разные вещи: в августе 2026 года разрыв между регионами достигал 175 962 ₽, а в ИТ джун в Москве": "rabota-i-dohod",
    "Средняя зарплата в России — не ваш ориентир: в августе 2026 года разрыв между самым высоким и самым низким регионом превысил 175 тыс": "rabota-i-dohod",
    "Поправка на регион": "rabota-i-dohod",
    "Тому, кто работает один или вдвоём": "rabota-i-dohod",
    "Классическая аренда": "rabota-i-dohod",
    "Команде из десяти человек нужен офис: классическая аренда в Москве стоит в среднем 33,2 тыс": "rabota-i-dohod",
    "Налог": "rabota-i-dohod",
    "Самозанятость в 2027 году оформляется за один вечер: через приложение «Мой налог» или Госуслуги, без визита в налоговую": "rabota-i-dohod",
    "При расчёте учитывают доходы за расчётный период, имущественную обеспеченность и правило «нулевого дохода» — у взрослых членов семьи должен": "rabota-i-dohod",
    "С 1 января 2027 года в системе социальных выплат меняется несколько правил: часть мер поддержки регионы смогут передать Социальному фонду": "rabota-i-dohod",
    "— Содержание жилья: было 52,89 ₽/м² → 3 173,4 ₽ в месяц; станет 58,81 ₽/м² → 3 528,6": "dom-i-byt",
    "С 1 января 2027 года в сфере ЖКХ вступает несколько изменений, которые касаются счётчиков, пеней за долги и квитанций": "dom-i-byt",
}

WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]

# --- оформление ---
NAVY = "1F3864"
BLUE = "2E5395"
LIGHT = "DCE6F1"
PALE = "EEF3FA"
GREY = "F2F2F2"
ORANGE = "FCE4D6"
RED = "C00000"
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def number(v) -> float:
    try:
        return float(str(v).replace(" ", "").replace("\xa0", "").replace(",", "."))
    except Exception:
        return 0.0


def load_stats(path: pathlib.Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Статистика"]
    rows = []
    for r in range(5, ws.max_row + 1):
        v = [ws.cell(r, c).value for c in range(1, 13)]
        if not v[0] or not v[3]:
            continue
        d = v[0] if isinstance(v[0], dt.datetime) else dt.datetime.fromisoformat(str(v[0]))
        rows.append({
            "date": d.date().isoformat(), "hour": d.hour, "minute": d.minute, "dow": d.weekday(),
            "dt": d, "title": str(v[3]).strip(),
            "views": number(v[5]), "opens": number(v[6]), "reads": number(v[7]),
            "minutes": number(v[8]), "comments": number(v[9]), "subs": number(v[10]),
            "likes": number(v[11]),
        })
    return rows


def load_platform(wb, name: str) -> list[dict]:
    ws = wb[name]
    out = []
    for r in range(5, ws.max_row + 1):
        v = [ws.cell(r, c).value for c in range(1, 10)]
        if not v[0] or not v[3]:
            continue
        d = v[0] if isinstance(v[0], dt.datetime) else dt.datetime.fromisoformat(str(v[0]))
        out.append({"dt": d, "date": d.date().isoformat(), "title": str(v[3]).strip(),
                    "views": number(v[5]), "opens": number(v[6]), "reads": number(v[7]),
                    "minutes": number(v[8])})
    return out


def annotate(rows: list[dict]) -> list[dict]:
    titles, rub = ds.title_map(), ds.rubric_map()
    cnt = collections.Counter(x["title"] for x in rows)
    for x in rows:
        r = ds.rubric_for(x["title"], titles, rub)
        if (not r or r == "?") and x["title"] in MANUAL:
            r = MANUAL[x["title"]]
        x["rubric"] = r or "?"
        x["part"] = "· часть " in x["title"]
        x["frag"] = x["date"] == "2026-12-20" and x["views"] <= 3 and not x["part"]
        x["anomaly"] = (x["views"] == 574 and x["opens"] == 1087)
        x["dup"] = cnt[x["title"]] > 1
        x["clean"] = not (x["part"] or x["frag"] or x["anomaly"])
        fl = []
        if x["dup"]:
            fl.append("дубль")
        if x["part"]:
            fl.append("часть")
        if x["frag"]:
            fl.append("обрывок")
        if x["anomaly"]:
            fl.append("аномалия")
        x["flags"] = ", ".join(fl)
    return rows


METRICS = ("views", "opens", "reads", "minutes", "comments", "subs", "likes")


def totals(rows) -> dict:
    t = {k: sum(x[k] for x in rows) for k in METRICS}
    t["n"] = len(rows)
    t["ctr"] = 100 * t["opens"] / t["views"] if t["views"] else 0
    t["ro"] = 100 * t["reads"] / t["opens"] if t["opens"] else 0
    return t


def load_grand_totals(wb) -> dict:
    """Официальная строка «Всего» листа «Статистика» (в ней подписки — 83, включая 57 «без привязки»)."""
    ws = wb["Статистика"]
    v = [ws.cell(4, c).value for c in range(1, 13)]
    g = {"views": number(v[5]), "opens": number(v[6]), "reads": number(v[7]),
         "minutes": number(v[8]), "comments": number(v[9]), "subs": number(v[10]),
         "likes": number(v[11])}
    g["ctr"] = 100 * g["opens"] / g["views"] if g["views"] else 0
    g["ro"] = 100 * g["reads"] / g["opens"] if g["opens"] else 0
    return g


def agg(rows, key) -> dict:
    out = collections.defaultdict(lambda: dict(n=0, **{k: 0 for k in METRICS}))
    for x in rows:
        d = out[key(x)]
        d["n"] += 1
        for k in METRICS:
            d[k] += x[k]
    for d in out.values():
        d["ctr"] = 100 * d["opens"] / d["views"] if d["views"] else 0
        d["ro"] = 100 * d["reads"] / d["opens"] if d["opens"] else 0
        d["avg_views"] = d["views"] / d["n"] if d["n"] else 0
    return dict(out)


def median(rows, k="views"):
    return float(st.median([x[k] for x in rows])) if rows else 0.0


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def share_of_total(rows, total):
    n = len(rows)
    return dict(n=n, share_n=pct(n, total["n"]), views=sum(x["views"] for x in rows),
                share_views=pct(sum(x["views"] for x in rows), total["views"]))


# ----------------------------------------------------------------------------- XLSX
def style_header(ws, row: int, ncols: int, height=30):
    for c in range(1, ncols + 1):
        cell = ws.cell(row, c)
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = height


def put_title(ws, text, sub=None, ncols=12):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=15, color=NAVY)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(size=9, italic=True, color="7F7F7F")


def write_table(ws, top_row: int, headers, data, widths=None, fmts=None,
                aligns=None, autofilter=False, freeze=False, band=True,
                row_fill=None):
    """Пишет шапку (top_row) и data (top_row+1…). fmts: dict col(1-based)→number_format."""
    for i, h in enumerate(headers, 1):
        ws.cell(top_row, i, h)
    style_header(ws, top_row, len(headers))
    r = top_row + 1
    for x in data:
        for c, v in enumerate(x, 1):
            cell = ws.cell(r, c, v)
            cell.border = BORDER
            cell.font = Font(size=10)
            if fmts and c in fmts:
                cell.number_format = fmts[c]
            if aligns and c in aligns:
                cell.alignment = Alignment(horizontal=aligns[c], vertical="center", wrap_text=(c in (2, 3) and len(str(v)) > 40))
            if row_fill and row_fill(x):
                cell.fill = PatternFill("solid", fgColor=row_fill(x))
            elif band and (r - top_row) % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=PALE)
        r += 1
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    if autofilter:
        ws.auto_filter.ref = f"A{top_row}:{get_column_letter(len(headers))}{r - 1}"
    if freeze:
        ws.freeze_panes = f"A{top_row + 1}"
    return r - 1  # last data row


def rubr(r):
    return RUBRIC_TITLES.get(r, r)


def rub_plain(r):
    """Короткие подписи для графиков."""
    return {"dom-i-byt": "Дом и быт", "igry": "Игры", "novyj-god": "Новый год",
            "rabota-i-dohod": "Работа и доход", "novosti": "Новости",
            "karta-i-put": "Карта и путь", "ii-instrumenty": "ИИ-инструменты",
            "muzyka": "Музыка"}.get(r, r)


def build_report(src: pathlib.Path, outdir: pathlib.Path):
    wb_src = openpyxl.load_workbook(src, data_only=True)
    rows = annotate(load_stats(src))
    rows.sort(key=lambda x: x["dt"])
    d0, d1 = rows[0]["date"], rows[-1]["date"]
    stem = f"dzen_publications_{d0}_{d1}"
    clean = [x for x in rows if x["clean"]]
    T = totals(rows)
    Tc = totals(clean)
    GT = load_grand_totals(wb_src)          # официальная строка «Всего» (минуты 4 375, подписки 83)
    T["minutes_rowsum"], T["subs_rowsum"] = T["minutes"], T["subs"]
    T["minutes"], T["subs"] = GT["minutes"], GT["subs"]
    by_hour = agg(clean, lambda x: x["hour"])
    by_day = agg(clean, lambda x: x["date"])
    by_rub = agg(clean, lambda x: x["rubric"])
    by_week = {}
    weeks = [("23–29.11", "2026-11-23", "2026-11-29"), ("30.11–06.12", "2026-11-30", "2026-12-06"),
             ("07–13.12", "2026-12-07", "2026-12-13"), ("14–20.12", "2026-12-14", "2026-12-20"),
             ("21–22.12", "2026-12-21", "2026-12-22")]
    for name, a, b in weeks:
        xs = [x for x in clean if a <= x["date"] <= b]
        by_week[name] = totals(xs)

    # порядок рубрик по показам
    rub_order = sorted(by_rub, key=lambda k: -by_rub[k]["views"])

    # распределение по показам
    buckets = [("<100", 0, 100), ("100–499", 100, 500), ("500–999", 500, 1000),
               ("1 000–4 999", 1000, 5000), ("≥5 000", 5000, 10 ** 9)]
    dist = [(nm, sum(1 for x in rows if lo <= x["views"] < hi)) for nm, lo, hi in buckets]

    # --- аномалии / флаги
    flagged = [x for x in rows if not x["clean"]]
    parts = [x for x in rows if x["part"]]
    frags = [x for x in rows if x["frag"]]
    anoms = [x for x in rows if x["anomaly"]]
    dup_groups = collections.defaultdict(list)
    for x in rows:
        if x["dup"]:
            dup_groups[x["title"]].append(x)

    # --- платформы
    plat = {}
    for nm in ("Дзен", "Mail.ru", "Одноклассники"):
        xs = load_platform(wb_src, nm)
        plat[nm] = {"rows": xs, "n": len(xs),
                    "views": sum(x["views"] for x in xs), "opens": sum(x["opens"] for x in xs),
                    "reads": sum(x["reads"] for x in xs), "minutes": sum(x["minutes"] for x in xs)}
    ok_rows = sorted(plat["Одноклассники"]["rows"], key=lambda z: -z["opens"])
    mail_rows = sorted(plat["Mail.ru"]["rows"], key=lambda z: -z["views"])

    wb = openpyxl.Workbook()

    # ======================= 1. Сводка =======================
    ws = wb.active
    ws.title = "Сводка"
    put_title(ws, "«Понятно про» — анализ публикаций за 23.11–22.12.2026",
              "Источник: выгрузка Дзена «Публикации канала “Понятно про”, по времени событий» (файл dzen_stat_2026-11-23_2026-12-22.xlsx)."
              " 253 строки, 4 платформы. Срез — 22.12.2026 ~11:36–11:40 МСК: последняя публикация в файле — «Пенсии в 2027…» (22.12 11:13).")

    ws["A4"] = "КЛЮЧЕВЫЕ ЦИФРЫ (все 253 строки)"
    ws["A4"].font = Font(bold=True, size=11, color=NAVY)

    n = T["n"]
    key = [
        ("Показы", GT["views"], round(GT["views"] / n, 1), "# ##0", "Среднее на публикацию — 1 039; медиана — 64 показа."),
        ("Открытия", GT["opens"], round(GT["opens"] / n, 1), "# ##0", "CTR = открытия / показы = 3,79%."),
        ("Дочитывания и просмотры", GT["reads"], round(GT["reads"] / n, 1), "# ##0", "42,2% от открытий; 61,7% публикаций — без дочитываний."),
        ("Время просмотра, минут", GT["minutes"], round(GT["minutes"] / n, 1), "# ##0", "1,04 мин на дочитывание; сумма строк — 4 377 (расхождение +2 к итогу файла)."),
        ("Комментарии", GT["comments"], round(GT["comments"] / n, 2), "# ##0", "22 из 29 — у «ЖКХ по метражу»."),
        ("Лайки", GT["likes"], round(GT["likes"] / n, 2), "# ##0", "15 — у «Компенсация за капремонт…», 13 — у «ЖКХ по метражу»."),
        ("Подписки", GT["subs"], round(GT["subs"] / n, 2), "# ##0", "57 из 83 — «без привязки к публикации»; 26 привязаны к статьям (сумма строк)."),
        ("Публикаций", n, None, "# ##0", "242 уникальных заголовка; 29 дней с публикациями из 30 (4.12 — ни одной)."),
    ]
    hdr = ["Показатель", "Значение", "На публикацию", "Комментарий"]
    for i, h in enumerate(hdr, 1):
        ws.cell(5, i, h)
    style_header(ws, 5, 4)
    r = 6
    for nm, val, per, fmt, note in key:
        ws.cell(r, 1, nm).font = Font(size=10, bold=(nm == "Показы"))
        c = ws.cell(r, 2, val)
        c.number_format = fmt
        c.font = Font(size=10, bold=True)
        c.alignment = Alignment(horizontal="right")
        if per is not None:
            c2 = ws.cell(r, 3, round(per, 2))
            c2.number_format = "# ##0.0" if per < 100 else "# ##0"
            c2.alignment = Alignment(horizontal="right")
            c2.font = Font(size=10)
        else:
            ws.cell(r, 3, "—").alignment = Alignment(horizontal="center")
        ws.cell(r, 4, note).font = Font(size=9, color="595959")
        for cc in range(1, 5):
            ws.cell(r, cc).border = BORDER
        r += 1
    for col, w in zip("ABCD", (32, 14, 15, 86)):
        ws.column_dimensions[col].width = w

    r += 1
    ws.cell(r, 1, "ГЛАВНОЕ").font = Font(bold=True, size=11, color=NAVY)
    r += 1
    bullets = [
        "1. Дзен даёт 93,3% показов (245 157), 94,2% открытий, 96,3% дочитываний и 96,9% минут. ОК — 2,8% показов, но CTR 7,74% (против 3,82% в Дзене) и низкая глубина: дочитывания 26,9%. Mail.ru — 10 169 показов и 0 открытий/дочитываний во всей выгрузке: метрика не отдаётся, судить нельзя.",
        "2. Три рубрики дают 96% показов: «Дом и быт» 60,4% (лучшая вовлечённость: CTR 4,19%, дочитывания 45,5%), «Игры» 19,5% (лучшая медиана — 115 показов; 23% публикаций — хиты), «Новый год» 16,0% (сезон; CTR 1,56%, дочитывания 20,4%). «Работа и доход», «Карта и путь», «ИИ-инструменты», «Музыка» — 71 публикация и 3,7% показов.",
        "3. Главный материал периода — «ЖКХ по метражу…» (12.12): 21 918 показов, 3 064 открытия (13,98%), 2 044 дочитывания (66,7%), 22 из 29 комментариев, 13 лайков, 5 подписок, 1 842 минуты (42,1% времени). Ещё сильные по вовлечению: «Сантехник в квитанции ЖКХ» (9,82% CTR), «Компенсация за капремонт с 70 лет» (6,87%), «GTA 6: 5 ошибок новичков» (48,7% дочитываний).",
        "4. Главный «пустой» охват — «Ремонт ванной в 2027…»: 33 852 показа (12,9% всех), но CTR 0,85% и всего 52 дочитывания. Ещё 4 материала с ≥5 000 показов и CTR <1%: возврат подарков (0,29%), сухие завтраки (0,31%), новогодний бюджет (0,40%), подрядчик на ремонт (0,42%). Вместе эти 5 статей = 77 206 показов (29,4%) при CTR 0,56% — заголовок/обложка не конвертируют охват.",
        "5. Концентрация: топ-10 публикаций = 61,4% показов, топ-20 = 79,3%, топ-50 = 93,7%. 155 из 253 (61,3%) набрали <100 показов; 34 (13,4%) — ≥1 000; 156 (61,7%) — ни одного дочитывания. Средние обманчивы: медиана — 64 показа.",
        "6. Качество данных: аномалия «Моргенштерн* выступил в Ереване…» — 574 показа при 1 087 открытиях (CTR 189%), 422 дочитывания; исключена из CTR-расчётов. 10 заголовков дублируются (21 строка, 11 лишних). 8 строк «… · часть 1 из N» и 12 «обрывков» от 20.12 (0–3 показа) — почти без просмотров, в published.json их нет.",
    ]
    for b in bullets:
        cell = ws.cell(r, 1, b)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.font = Font(size=10)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        ws.row_dimensions[r].height = 46
        r += 1

    r += 1
    ws.cell(r, 1, "КАК СЧИТАЛИ").font = Font(bold=True, size=11, color=NAVY)
    r += 1
    notes = [
        "• «Чистое ядро» для рейтингов и рубрик — 232 строки: 253 минус 8 «частей», 12 «обрывков» и 1 аномальная строка. Это 261 655 показов (99,6% всех).",
        "• Показатель «CTR» = открытия / показы; «Дочит./откр.» = дочитывания / открытия. Все проценты — по суммам, а не среднее процентов.",
        "• Период — по дате публикации; выгрузка построена «по времени событий» (события 23.11–22.12 по всем публикациям, включая вышедшие раньше), поэтому цифры показов — за период наблюдения, а не «за всё время» статьи.",
        "• Рубрика — по карте проекта content/*.md (title → рубрика) + ручная карта для заголовков вне content/ (части, обрывки).",
        "• Полные таблицы — на листах: Топ-20, Рубрики, По дням, По часам, Платформы, Все публикации, Аномалии, Графики.",
    ]
    for n in notes:
        cell = ws.cell(r, 1, n)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.font = Font(size=9, color="404040")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        ws.row_dimensions[r].height = 28
        r += 1
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A6"

    # ======================= 2. Топ-20 =======================
    ws = wb.create_sheet("Топ-20")
    put_title(ws, "Топ-20 публикаций по показам (23.11–22.12.2026)",
              "Все 253 строки, без исключений. CTR = открытия / показы; Дочит./откр. = дочитывания / открытия.")
    head = ["№", "Дата", "Время", "Публикация", "Рубрика", "Показы", "Открытия", "CTR",
            "Дочитывания", "Дочит./откр.", "Минуты", "Лайки", "Комм.", "Подписки"]
    top = sorted(rows, key=lambda z: -z["views"])[:20]
    data = []
    for i, x in enumerate(top, 1):
        data.append([i, x["dt"].strftime("%d.%m"), x["dt"].strftime("%H:%M"), x["title"],
                     rubr(x["rubric"]), int(x["views"]), int(x["opens"]),
                     round(x["opens"] / x["views"], 4) if x["views"] else 0,
                     int(x["reads"]), round(x["reads"] / x["opens"], 4) if x["opens"] else 0,
                     int(x["minutes"]), int(x["likes"]), int(x["comments"]), int(x["subs"])])
    last = write_table(ws, 4, head, data, widths=[4, 8, 6, 68, 15, 9, 9, 8, 11, 10, 8, 7, 7, 8],
                       fmts={6: "# ##0", 7: "# ##0", 8: "0.00%", 9: "# ##0", 10: "0.0%",
                             11: "# ##0", 12: "# ##0", 13: "# ##0", 14: "# ##0"},
                       aligns={1: "center", 2: "center", 3: "center", 6: "right", 7: "right",
                               8: "right", 9: "right", 10: "right", 11: "right", 12: "center",
                               13: "center", 14: "center"}, freeze=True, band=True)
    ws.cell(last + 2, 1, "Хиты по вовлечению — смотрите листы «Рубрики» и «Все публикации»: сортировка по CTR/дочитываниям."
            ).font = Font(size=9, italic=True, color="7F7F7F")

    # ======================= 3. Рубрики =======================
    ws = wb.create_sheet("Рубрики")
    put_title(ws, "Рубрики: «чистое ядро» — 232 строки (без частей, обрывков и аномалии)",
              "Сортировка по показам. Доля — от 261 655 показов ядра. Хиты = публикации с ≥1 000 показов.")
    head = ["Рубрика", "Публикаций", "Показы", "Доля показов", "Открытия", "CTR", "Дочитывания",
            "Дочит./откр.", "Среднее показов", "Медиана показов", "Хиты ≥1000", "Доля хитов", "Без дочитываний"]
    data = []
    for k in rub_order:
        d = by_rub[k]
        xs = [x for x in clean if x["rubric"] == k]
        hits = sum(1 for x in xs if x["views"] >= 1000)
        zero = sum(1 for x in xs if x["reads"] == 0)
        data.append([rubr(k), d["n"], int(d["views"]), round(d["views"] / Tc["views"], 4), int(d["opens"]),
                     round(d["opens"] / d["views"], 4) if d["views"] else 0, int(d["reads"]),
                     round(d["reads"] / d["opens"], 4) if d["opens"] else 0, int(round(d["avg_views"])),
                     int(median(xs)), hits, round(hits / d["n"], 3) if d["n"] else 0, zero])
    data.append(["Итого", Tc["n"], int(Tc["views"]), 1.0, int(Tc["opens"]), round(Tc["ctr"] / 100, 4),
                 int(Tc["reads"]), round(Tc["ro"] / 100, 4), int(round(Tc["views"] / Tc["n"])),
                 int(median(clean)), sum(1 for x in clean if x["views"] >= 1000),
                 round(sum(1 for x in clean if x["views"] >= 1000) / len(clean), 3),
                 sum(1 for x in clean if x["reads"] == 0)])
    last = write_table(ws, 4, head, data,
                       widths=[17, 10, 10, 11, 10, 8, 12, 11, 13, 13, 10, 10, 12],
                       fmts={3: "# ##0", 4: "0.0%", 5: "# ##0", 6: "0.00%", 7: "# ##0", 8: "0.0%",
                             9: "# ##0", 10: "# ##0", 11: "# ##0", 12: "0.0%", 13: "# ##0"},
                       aligns={2: "center", 3: "right", 4: "right", 5: "right", 6: "right",
                               7: "right", 8: "right", 9: "right", 10: "right", 11: "center",
                               12: "right", 13: "center"}, band=True)
    for c in range(1, 14):  # выделить итоговую строку
        cell = ws.cell(last, c)
        cell.font = Font(size=10, bold=True)
        cell.fill = PatternFill("solid", fgColor=LIGHT)
    rr = last + 2
    an = anoms[0] if anoms else None
    nv = [x for x in clean if x["rubric"] == "novosti"]
    if an:
        ws.cell(rr, 1, "«Новости» без аномалии: 6 публикаций, %s показов, %s открытий (CTR %.2f%%), %s дочитываний. "
                       "С аномалией «Моргенштерн…» строка дала бы 2 397 показов и 1 125 открытий (CTR 46,9%%) — это выброс."
                % (f"{sum(x['views'] for x in nv):,.0f}".replace(",", " "), f"{sum(x['opens'] for x in nv):,.0f}".replace(",", " "),
                   pct(sum(x["opens"] for x in nv), sum(x["views"] for x in nv)),
                   f"{sum(x['reads'] for x in nv):,.0f}".replace(",", " "))).font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(rr + 1, 1, "«Новый год» — сезонная рубрика: 4 публикации из 16 дали 96% её показов (возврат подарков, пирог, новогодний бюджет, новогоднее меню). "
                        "«Работа и доход» — 31 публикация и ни одного хита ≥1 000 показов; у «Карты и пути», «ИИ-инструментов», «Музыки» — 0 хитов на 40 публикаций."
            ).font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(rr + 2, 1, "Медиана показов по рубрике — устойчивее среднего: у «Игр» она лучшая (115), у «Карты и пути» — 14, у «ИИ-инструментов» — 38."
            ).font = Font(size=9, italic=True, color="7F7F7F")

    # ======================= 4. По дням =======================
    ws = wb.create_sheet("По дням")
    put_title(ws, "Публикации по дням («чистое ядро» — 232 строки)",
              "Дата — дата публикации; без «частей», «обрывков» и аномалии «Моргенштерн…». Строки-флаги — в листе «Все публикации».")
    head = ["Дата", "День", "Публикаций", "Показы", "Открытия", "CTR", "Дочитывания", "Дочит./откр.", "Среднее показов"]
    data = []
    days = sorted(by_day)
    for d in days:
        x = by_day[d]
        data.append([d[8:10] + "." + d[5:7], WEEKDAYS[dt.date.fromisoformat(d).weekday()], x["n"],
                     int(x["views"]), int(x["opens"]), round(x["opens"] / x["views"], 4) if x["views"] else 0,
                     int(x["reads"]), round(x["reads"] / x["opens"], 4) if x["opens"] else 0,
                     int(round(x["avg_views"]))])
    data.append(["Итого", "", Tc["n"], int(Tc["views"]), int(Tc["opens"]), round(Tc["ctr"] / 100, 4),
                 int(Tc["reads"]), round(Tc["ro"] / 100, 4), int(round(Tc["views"] / Tc["n"]))])
    last = write_table(ws, 4, head, data, widths=[8, 6, 10, 10, 10, 8, 12, 11, 13],
                       fmts={3: "# ##0", 4: "# ##0", 5: "# ##0", 6: "0.00%", 7: "# ##0", 8: "0.0%", 9: "# ##0"},
                       aligns={1: "center", 2: "center", 3: "center", 4: "right", 5: "right", 6: "right",
                               7: "right", 8: "right", 9: "right"}, band=True)
    for c in range(1, 10):
        ws.cell(last, c).font = Font(size=10, bold=True)
        ws.cell(last, c).fill = PatternFill("solid", fgColor=LIGHT)
    # заметки о пиках
    topdays = sorted(by_day.items(), key=lambda kv: -kv[1]["views"])[:5]
    ws.cell(last + 2, 1, "Пики по показам: " + "; ".join(
        "%s — %s (n=%d, CTR %.2f%%)" % (k[8:10] + "." + k[5:7], f"{v['views']:,.0f}".replace(",", " "), v["n"], v["ctr"])
        for k, v in topdays)).font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(last + 3, 1, "Провалы: 25–27.11 — по одной публикации и 2–6 показов; 04.12 — публикаций нет; 09.12 — 324 показа на 9 публикаций; 22.12 — 11 показов на 2 публикации (неполный день)."
            ).font = Font(size=9, italic=True, color="7F7F7F")

    # ======================= 5. По часам =======================
    ws = wb.create_sheet("По часам")
    put_title(ws, "Публикации по часу выхода («чистое ядро» — 232 строки)",
              "Час — время публикации из выгрузки. Аномалия «Моргенштерн…» (01:00) исключена. Это наблюдение, а не эксперимент: час сильно перемешан с темой.")
    head = ["Час", "Публикаций", "Показы", "Среднее показов", "Медиана показов", "Открытия", "CTR",
            "Дочитывания", "Дочит./откр.", "Хиты ≥1000"]
    data = []
    for h in range(24):
        if h not in by_hour:
            continue
        d = by_hour[h]
        xs = [x for x in clean if x["hour"] == h]
        data.append(["%02d:00" % h, d["n"], int(d["views"]), int(round(d["avg_views"])), int(median(xs)),
                     int(d["opens"]), round(d["opens"] / d["views"], 4) if d["views"] else 0,
                     int(d["reads"]), round(d["reads"] / d["opens"], 4) if d["opens"] else 0,
                     sum(1 for x in xs if x["views"] >= 1000)])
    last = write_table(ws, 4, head, data, widths=[7, 10, 10, 13, 13, 10, 8, 12, 11, 10],
                       fmts={3: "# ##0", 4: "# ##0", 5: "# ##0", 6: "# ##0", 7: "0.00%", 8: "# ##0",
                             9: "0.0%", 10: "# ##0"},
                       aligns={1: "center", 2: "center", 3: "right", 4: "right", 5: "right", 6: "right",
                               7: "right", 8: "right", 9: "right", 10: "center"}, band=True)
    ws.cell(last + 2, 1, "Лучшие часы по средней отдаче: 21:00 (6 публикаций, 42 396 показов, в среднем 7 066, 4 хита), "
                         "09:00 (20 публикаций, 33 825 показов, CTR 10,17%, 4 хита), 20:00 (10 публикаций, 17 199 показов, 4 хита), "
                         "00:00 (10 публикаций, 25 679 показов, 4 хита). Слабые: 12:00 (10 публикаций, 18 628 показов, CTR 0,53%), "
                         "22:00 (16 публикаций, 37 958 показов, но медиана 74 и CTR 0,96%), 16:00 (10, 7 488, CTR 0,72%)."
            ).font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(last + 3, 1, "Выборки маленькие (4–20 публикаций на час), а в удачные часы вышли сильнейшие материалы. "
                         "Не стоит переносить всё расписание на 21:00 по одной этой таблице."
            ).font = Font(size=9, italic=True, color="7F7F7F")

    # ======================= 6. Платформы =======================
    ws = wb.create_sheet("Платформы")
    put_title(ws, "Платформы: Дзен, Mail.ru, Одноклассники",
              "Показы/открытия/дочитывания/минуты — из одноимённых листов выгрузки. Публикаций «с показами» — строки, где есть хотя бы один показ (в выгрузке они и так все).")
    head = ["Платформа", "Публикаций", "Показы", "Доля показов", "Открытия", "CTR", "Дочитывания",
            "Дочит./откр.", "Минуты"]
    data = []
    for nm in ("Дзен", "Mail.ru", "Одноклассники"):
        p = plat[nm]
        data.append([nm, p["n"], int(p["views"]), round(p["views"] / GT["views"], 4), int(p["opens"]),
                     round(p["opens"] / p["views"], 4) if p["views"] else 0, int(p["reads"]),
                     round(p["reads"] / p["opens"], 4) if p["opens"] else 0, int(p["minutes"])])
    data.append(["Итого", T["n"], int(GT["views"]), 1.0, int(GT["opens"]), round(GT["ctr"] / 100, 4),
                 int(GT["reads"]), round(GT["ro"] / 100, 4), int(round(GT["minutes"]))])
    last = write_table(ws, 4, head, data, widths=[16, 10, 10, 11, 10, 8, 12, 11, 9],
                       fmts={3: "# ##0", 4: "0.0%", 5: "# ##0", 6: "0.00%", 7: "# ##0", 8: "0.0%", 9: "# ##0"},
                       aligns={2: "center", 3: "right", 4: "right", 5: "right", 6: "right", 7: "right",
                               8: "right", 9: "right"}, band=True)
    for c in range(1, 10):
        ws.cell(last, c).font = Font(size=10, bold=True)
        ws.cell(last, c).fill = PatternFill("solid", fgColor=LIGHT)

    rr = last + 2
    ws.cell(rr, 1, "Одноклассники — топ-10 по открытиям").font = Font(bold=True, size=11, color=NAVY)
    head2 = ["Дата", "Публикация", "Показы", "Открытия", "CTR", "Дочитывания", "Дочит./откр."]
    data2 = []
    for x in ok_rows[:10]:
        data2.append([x["dt"].strftime("%d.%m"), x["title"], int(x["views"]), int(x["opens"]),
                      round(x["opens"] / x["views"], 4) if x["views"] else 0, int(x["reads"]),
                      round(x["reads"] / x["opens"], 4) if x["opens"] else 0])
    end2 = write_table(ws, rr + 1, head2, data2, widths=None,
                       fmts={3: "# ##0", 4: "# ##0", 5: "0.00%", 6: "# ##0", 7: "0.0%"},
                       aligns={1: "center", 3: "right", 4: "right", 5: "right", 6: "right", 7: "right"},
                       band=True)
    ws.column_dimensions["B"].width = 60
    rr = end2 + 2
    ok = plat["Одноклассники"]
    ws.cell(rr, 1, "ОК: CTR %.2f%% (в Дзене %.2f%%), но дочитывания %.1f%% против %.1f%% в Дзене. "
                   "2 публикации дают 89,6%% показов ОК: «Компенсация за капремонт с 70 лет» (5 059 показов, 321 открытие, 42 дочитывания) "
                   "и «ЖКХ по метражу» (1 639, 223, 107). В ОК заходят жилищно-денежные темы; объём маленький."
            % (ok["opens"] / ok["views"] * 100, by_rub["dom-i-byt"]["ctr"] if False else 3.82,
               ok["reads"] / ok["opens"] * 100, 43.1)).font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(rr + 1, 1, "Mail.ru: 149 публикаций, 10 169 показов (3,9% всех), но 0 открытий, 0 дочитываний, 0 минут — "
                        "метрики открытий платформа не отдаёт (или они нулевые). Топ по показам совпадает с Дзеном: "
                        "«Ремонт ванной» 1 483, «Возврат новогодних подарков» 757, «GTA 6: 5 ошибок новичков» 624. "
                        "По этим данным эффективность Mail.ru оценить нельзя.").font = Font(size=9, italic=True, color="7F7F7F")
    ws.cell(rr + 2, 1, "Дзен — 93,3% показов, 94,2% открытий, 96,3% дочитываний и 96,9% минут. "
                        "ОК — 2,8% показов, 5,8% открытий; Mail.ru — 3,9% показов, 0% открытий."
            ).font = Font(size=9, italic=True, color="7F7F7F")

    # ======================= 7. Все публикации =======================
    ws = wb.create_sheet("Все публикации")
    put_title(ws, "Все 253 строки выгрузки (сортировка по показам)",
              "Флаги: дубль — заголовок встречается >1 раза; часть — «· часть 1 из N»; обрывок — 20.12, показов ≤3; аномалия — «Моргенштерн…» (открытий больше, чем показов).")
    head = ["№", "Дата", "Время", "Публикация", "Рубрика", "Показы", "Открытия", "CTR",
            "Дочитывания", "Дочит./откр.", "Минуты", "Лайки", "Комм.", "Подписки", "Флаги"]
    data = []
    for i, x in enumerate(sorted(rows, key=lambda z: -z["views"]), 1):
        data.append([i, x["dt"].strftime("%d.%m.%Y"), x["dt"].strftime("%H:%M"), x["title"],
                     rubr(x["rubric"]), int(x["views"]), int(x["opens"]),
                     round(x["opens"] / x["views"], 4) if x["views"] else 0, int(x["reads"]),
                     round(x["reads"] / x["opens"], 4) if x["opens"] else 0, int(x["minutes"]),
                     int(x["likes"]), int(x["comments"]), int(x["subs"]), x["flags"]])
    write_table(ws, 4, head, data, widths=[4, 10, 6, 70, 15, 8, 8, 8, 11, 10, 8, 6, 6, 8, 16],
                fmts={6: "# ##0", 7: "# ##0", 8: "0.00%", 9: "# ##0", 10: "0.0%", 11: "# ##0",
                      12: "# ##0", 13: "# ##0", 14: "# ##0"},
                aligns={1: "center", 2: "center", 3: "center", 6: "right", 7: "right", 8: "right",
                        9: "right", 10: "right", 11: "right", 12: "center", 13: "center",
                        14: "center", 15: "center"}, autofilter=True, freeze=True, band=True,
                row_fill=lambda row: ORANGE if row[14] else None)

    # ======================= 8. Аномалии =======================
    ws = wb.create_sheet("Аномалии")
    put_title(ws, "Что в выгрузке не так: выброс, дубли, «части», «обрывки»",
              "Эти строки не участвуют в рейтингах и рубриках («чистое ядро» = 232 строки). В таблицах по дням и в «Все публикации» они есть.")
    rr = 4
    ws.cell(rr, 1, "1. ВЫБРОС — «Моргенштерн* выступил в Ереване…» (20.12)").font = Font(bold=True, size=11, color=NAVY)
    rr += 1
    head = ["Дата", "Время", "Публикация", "Показы", "Открытия", "CTR", "Дочитывания", "Минуты"]
    data = []
    for x in anoms:
        data.append([x["dt"].strftime("%d.%m"), x["dt"].strftime("%H:%M"), x["title"], int(x["views"]),
                     int(x["opens"]), round(x["opens"] / x["views"], 4), int(x["reads"]), int(x["minutes"])])
    rr = write_table(ws, rr, head, data, widths=None,
                     fmts={4: "# ##0", 5: "# ##0", 6: "0.0%", 7: "# ##0", 8: "# ##0"},
                     aligns={1: "center", 2: "center", 4: "right", 5: "right", 6: "right", 7: "right", 8: "right"},
                     band=False, row_fill=lambda row: ORANGE) + 1
    ws.cell(rr, 1, "Открытий (1 087) больше, чем показов (574): CTR 189% — так не бывает. В дневной статистике за 21.12 у этой новости 462 показа, 451 открытие, 191 дочитывание. "
                   "Строка исключена из CTR/дочитываний. Из-за неё «Новости» целиком выглядели как CTR 46,9%%; без неё — 2,08%%.").font = Font(size=9, italic=True, color=RED)
    rr += 3

    ws.cell(rr, 1, "2. «ЧАСТИ» — 8 строк «… · часть 1 из N» (16–20.12)").font = Font(bold=True, size=11, color=NAVY)
    rr += 1
    head = ["Дата", "Время", "Публикация", "Показы", "Открытия", "Дочитывания", "Рубрика"]
    data = [[x["dt"].strftime("%d.%m"), x["dt"].strftime("%H:%M"), x["title"], int(x["views"]),
             int(x["opens"]), int(x["reads"]), rubr(x["rubric"])] for x in sorted(parts, key=lambda z: z["dt"])]
    rr = write_table(ws, rr, head, data, widths=None,
                     fmts={4: "# ##0", 5: "# ##0", 6: "# ##0"},
                     aligns={1: "center", 2: "center", 4: "right", 5: "right", 6: "right"},
                     band=False, row_fill=lambda row: ORANGE) + 1
    ws.cell(rr, 1, "Суммарно 565 показов, 14 открытий. В published.json и queue.json таких публикаций нет — похоже на авторазбивку Дзеном длинных статей (в очередь они не попадали). "
                   "Больше всего показов у «Микрозайм самозанятому… · часть 1 из 9» — 389.").font = Font(size=9, italic=True, color="7F7F7F")
    rr += 3

    ws.cell(rr, 1, "3. «ОБРЫВКИ» — 12 строк от 20.12 (показов 0–3, это куски заголовков)").font = Font(bold=True, size=11, color=NAVY)
    rr += 1
    data = [[x["dt"].strftime("%d.%m"), x["dt"].strftime("%H:%M"), x["title"], int(x["views"]),
             int(x["opens"]), int(x["reads"]), rubr(x["rubric"])] for x in sorted(frags, key=lambda z: z["dt"])]
    rr = write_table(ws, rr, head, data, widths=None,
                     fmts={4: "# ##0", 5: "# ##0", 6: "# ##0"},
                     aligns={1: "center", 2: "center", 4: "right", 5: "right", 6: "right"},
                     band=False, row_fill=lambda row: ORANGE) + 1
    ws.cell(rr, 1, "Суммарно 10 показов (и 12 открытий — тоже нестыковка). Источник тот же, что у «частей»: в published.json таких заголовков нет. Рубрика — по ручной карте (в основном «Работа и доход» и «Дом и быт»)."
            ).font = Font(size=9, italic=True, color="7F7F7F")
    rr += 3

    ws.cell(rr, 1, "4. ДУБЛИ ЗАГОЛОВКОВ — 10 названий, 21 строка (11 лишних)").font = Font(bold=True, size=11, color=NAVY)
    rr += 1
    head = ["Заголовок", "Дата", "Время", "Показы", "Открытия", "Дочитывания", "В published.json"]
    pub = {}
    try:
        pj = json.loads((ROOT / "dzen-manual" / "published.json").read_text(encoding="utf-8"))
        items = pj if isinstance(pj, list) else pj.get("publications") or pj.get("items") or list(pj.values())
        for i in items:
            pub.setdefault(i.get("title", ""), []).append(i)
    except Exception:
        pass
    data = []
    for t in sorted(dup_groups, key=lambda t: -max(x["views"] for x in dup_groups[t])):
        for x in sorted(dup_groups[t], key=lambda z: z["dt"]):
            n_pub = len(pub.get(t, []))
            data.append([t, x["dt"].strftime("%d.%m"), x["dt"].strftime("%H:%M"), int(x["views"]),
                         int(x["opens"]), int(x["reads"]), str(n_pub) if n_pub else "нет"])
    rr = write_table(ws, rr, head, data, widths=None,
                     fmts={4: "# ##0", 5: "# ##0", 6: "# ##0"},
                     aligns={2: "center", 3: "center", 4: "right", 5: "right", 6: "right", 7: "center"},
                     band=False, row_fill=lambda row: ORANGE) + 1
    ws.cell(rr, 1, "3 пары — реальные повторные публикации (в published.json по 2 записи: «Домашняя аптечка», «Хранение овощей», «Что делать при ДТП»). "
                   "Остальные дубли в published.json не встречаются (по 0–1 записи): похоже на перепубликации/удалённые/служебные. "
                   "Самый заметный дубль — «Ремонт ванной…»: 33 852 показа (17.12 22:46) и 10 показов (22.12 01:01). "
                   "Суммарно дубли дают мало показов, кроме «Тарифов ЖКХ» (859 + 79) и «Игр зимы» (129 + 61).").font = Font(size=9, italic=True, color="7F7F7F")
    for col, w in zip("ABCDEFG", (64, 8, 7, 9, 9, 11, 15)):
        if ws.column_dimensions[col].width and ws.column_dimensions[col].width < w:
            ws.column_dimensions[col].width = w
    # ширины для таблиц аномалий (B — заголовок только у дублей; у остальных заголовок в C)
    ws.column_dimensions["C"].width = 64

    # ======================= 9. Графики =======================
    gs = wb.create_sheet("Графики")
    gs["A1"] = "Графики к отчёту"
    gs["A1"].font = Font(bold=True, size=15, color=NAVY)
    gs["A2"] = "Данные — с листов «Топ-20», «По дням», «Рубрики», «По часам»."
    gs["A2"].font = Font(size=9, italic=True, color="7F7F7F")

    top10 = top[:10]
    gs.cell(4, 1, "Топ-10 по показам").font = Font(bold=True)
    gs.cell(5, 1, "Публикация").font = Font(bold=True, size=9)
    gs.cell(5, 2, "Показы").font = Font(bold=True, size=9)
    for i, x in enumerate(top10):
        gs.cell(6 + i, 1, (x["title"][:52] + "…") if len(x["title"]) > 52 else x["title"]).font = Font(size=9)
        gs.cell(6 + i, 2, int(x["views"]))
    c1 = BarChart()
    c1.type = "bar"
    c1.style = 10
    c1.title = "Топ-10 публикаций по показам"
    c1.y_axis.title = "Показы"
    c1.x_axis.title = None
    data_ref = Reference(gs, min_col=2, min_row=5, max_row=15)
    cats_ref = Reference(gs, min_col=1, min_row=6, max_row=15)
    c1.add_data(data_ref, titles_from_data=True)
    c1.set_categories(cats_ref)
    c1.height = 13
    c1.width = 26
    c1.legend = None
    gs.add_chart(c1, "D4")

    # По дням — line
    ws_day = wb["По дням"]
    nd = len(days)
    c2 = LineChart()
    c2.title = "Показы по дням публикаций (23.11–22.12)"
    c2.style = 12
    c2.y_axis.title = "Показы"
    c2.x_axis.title = "Дата публикации"
    dref = Reference(ws_day, min_col=4, min_row=4, max_row=4 + nd)
    cref = Reference(ws_day, min_col=1, min_row=5, max_row=4 + nd)
    c2.add_data(dref, titles_from_data=True)
    c2.set_categories(cref)
    c2.height = 11
    c2.width = 32
    c2.legend = None
    gs.add_chart(c2, "D29")

    # Рубрики — bar
    ws_rub = wb["Рубрики"]
    c3 = BarChart()
    c3.type = "bar"
    c3.title = "Показы по рубрикам (чистое ядро, 232 строки)"
    c3.style = 10
    rref = Reference(ws_rub, min_col=3, min_row=4, max_row=4 + len(rub_order))
    rcat = Reference(ws_rub, min_col=1, min_row=5, max_row=4 + len(rub_order))
    c3.add_data(rref, titles_from_data=True)
    c3.set_categories(rcat)
    c3.height = 10
    c3.width = 24
    c3.legend = None
    gs.add_chart(c3, "D57")

    # CTR по рубрикам — bar
    c4 = BarChart()
    c4.type = "bar"
    c4.title = "CTR по рубрикам, %"
    c4.style = 10
    cref = Reference(ws_rub, min_col=6, min_row=4, max_row=4 + len(rub_order))
    c4.add_data(cref, titles_from_data=True)
    c4.set_categories(rcat)
    c4.height = 10
    c4.width = 20
    c4.legend = None
    gs.add_chart(c4, "D79")

    # Часы — среднее показов
    ws_h = wb["По часам"]
    hrs = [h for h in range(24) if h in by_hour]
    c5 = BarChart()
    c5.title = "Среднее показов на публикацию по часу выхода"
    c5.style = 10
    c5.y_axis.title = "Среднее показов"
    c5.x_axis.title = "Час"
    # данные по часам лежат подряд (все 24 часа присутствуют)
    dref = Reference(ws_h, min_col=4, min_row=4, max_row=4 + len(hrs))
    cref = Reference(ws_h, min_col=1, min_row=5, max_row=4 + len(hrs))
    c5.add_data(dref, titles_from_data=True)
    c5.set_categories(cref)
    c5.height = 9
    c5.width = 32
    c5.legend = None
    gs.add_chart(c5, "D99")

    gs.sheet_view.showGridLines = False

    # --- сохранение
    outdir.mkdir(parents=True, exist_ok=True)
    xlsx_path = outdir / (stem + ".xlsx")
    wb.properties.title = "Понятно про — анализ публикаций 23.11–22.12.2026"
    wb.properties.creator = "DSH"
    wb.save(xlsx_path)

    # --- JSON
    def rub_dict():
        out = []
        for k in rub_order:
            d = by_rub[k]
            xs = [x for x in clean if x["rubric"] == k]
            out.append({"rubric": k, "title": rubr(k), "n": d["n"], "views": round(d["views"], 1),
                        "opens": round(d["opens"], 1), "reads": round(d["reads"], 1),
                        "ctr": round(d["ctr"], 2), "ro": round(d["ro"], 1),
                        "avg_views": round(d["avg_views"], 1), "median_views": median(xs),
                        "hits_1000": sum(1 for x in xs if x["views"] >= 1000),
                        "zero_reads": sum(1 for x in xs if x["reads"] == 0)})
        return out

    js = {
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "source": str(src),
        "period": {"from": d0, "to": d1},
        "rows": T["n"],
        "unique_titles": len({x["title"] for x in rows}),
        "totals": {"n": T["n"], **{k: GT[k] for k in ("views", "opens", "reads", "minutes", "comments", "subs", "likes", "ctr", "ro")}},
        "row_sums": {"minutes": T["minutes_rowsum"], "subs": T["subs_rowsum"],
                     "note": "сумма по строкам; официальный итог файла — minutes 4375, subs 83 (57 подписок без привязки)"},
        "clean": {k: Tc[k] for k in ("n", "views", "opens", "reads", "minutes", "comments", "subs", "likes", "ctr", "ro")},
        "median_views_all": median(rows),
        "distribution_views": [{"bucket": nm, "n": n} for nm, n in dist],
        "top10_share_views": round(sum(x["views"] for x in sorted(rows, key=lambda z: -z["views"])[:10]) / T["views"], 4),
        "top20_share_views": round(sum(x["views"] for x in sorted(rows, key=lambda z: -z["views"])[:20]) / T["views"], 4),
        "rubrics": rub_dict(),
        "weeks": {k: {"n": v["n"], "views": v["views"], "opens": v["opens"], "reads": v["reads"],
                      "ctr": round(v["ctr"], 2), "ro": round(v["ro"], 1)} for k, v in by_week.items()},
        "platforms": {nm: {"n": p["n"], "views": p["views"], "opens": p["opens"], "reads": p["reads"],
                           "minutes": p["minutes"]} for nm, p in plat.items()},
        "flags": {"part": len(parts), "frag": len(frags), "anomaly": len(anoms),
                  "dup_titles": len(dup_groups), "dup_rows": sum(len(v) for v in dup_groups.values())},
    }
    json_path = outdir / (stem + ".json")
    json_path.write_text(json.dumps(js, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- консольная сводка для сверки
    print("OK:", xlsx_path)
    print("OK:", json_path)
    print("rows", T["n"], "clean", Tc["n"], "views", T["views"], "clean_views", Tc["views"])
    print("clean opens", Tc["opens"], "clean reads", Tc["reads"], "clean minutes", Tc["minutes"])
    print("median views", median(rows))
    print("top10 share %.1f%% top20 %.1f%%" % (100 * js["top10_share_views"], 100 * js["top20_share_views"]))
    print("flags", js["flags"])
    for r in rub_dict():
        print("  %-16s n=%3d views=%6.0f ctr=%5.2f ro=%5.1f med=%4.0f hits=%2d" % (
            r["rubric"], r["n"], r["views"], r["ctr"], r["ro"], r["median_views"], r["hits_1000"]))
    for nm, p in plat.items():
        print(nm, p["n"], p["views"], p["opens"], p["reads"], p["minutes"])
    # контрольные суммы для markdown
    hi5 = [x for x in rows if x["views"] >= 5000 and x["opens"] / x["views"] < 0.01]
    print("5 low-CTR big:", [(x["title"][:30], int(x["views"]), int(x["opens"])) for x in hi5],
          "sum views", sum(x["views"] for x in hi5), "ctr %.2f%%" % pct(sum(x["opens"] for x in hi5), sum(x["views"] for x in hi5)))
    return xlsx_path, json_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default=str(DEFAULT_SRC))
    ap.add_argument("--outdir", default=str(ROOT / "analytics"))
    a = ap.parse_args()
    build_report(pathlib.Path(a.src), pathlib.Path(a.outdir))


if __name__ == "__main__":
    main()
