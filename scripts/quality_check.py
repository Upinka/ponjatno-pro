#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка качества статей: ищет типовые проблемы автогенерации.

    python scripts/quality_check.py                 # все статьи
    python scripts/quality_check.py --days 7        # только свежие
    python scripts/quality_check.py --fail-under 70 # код выхода 1, если есть статьи ниже порога

Отчёт пишется в reports/quality.md
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "quality.md"
MSK = datetime.now().astimezone().tzinfo

sys.path.insert(0, str(ROOT))
import build  # noqa: E402

# региональные и фактические артефакты: для российского канала это красный флаг
FOREIGN_MARKERS = [
    "тенге", "казахстан", "беларус", "гривн", "злот", "рупий", "лари", "kzt",
]
# признаки выдуманной арифметики: «за 500 ₽ приходило 620 ₽»
SUSPICIOUS_MONEY = [
    r"за\s*\d[\d\s]*₽[^.]{0,60}приходило",
    r"приходило\s*\d[\d\s]*₽",
    r"выгоднее\s+пополнять",
    r"комисси\w*\s+пополнения\s+от\s+\d+\s*%\s+до\s+\d+\s*%",
]
# допустимые границы объёма по типу материала
LENGTH_LIMITS = {
    "note": (800, 2400),
    "instruction": (5500, 14000),
    "article": (7500, 26000),
}
FILLER = [
    "в современном мире", "как мы знаем", "важно отметить", "стоит отметить",
    "в заключение", "данная статья", "в этой статье", "как известно",
    "не секрет, что", "в наше время", "играет важную роль",
]
UNSOURCED_CLAIM = ["учёные выяснили", "исследование показало", "доказано", "статистика говорит"]
META = ["данный материал", "в данном материале", "я как ии", "как нейросеть"]


def paragraphs(md: str) -> list[str]:
    chunks = re.split(r"\n\s*\n", md)
    return [c.strip() for c in chunks if c.strip()]


def check(article) -> tuple[int, list[tuple[str, str]]]:
    issues: list[tuple[str, str]] = []
    body = article.body_md
    text = re.sub(r"[#>*_`\[\]()!]", " ", body)
    low = body.lower()
    words = len(text.split())
    chars = len(body)
    score = 100

    def add(sev: str, msg: str, penalty: int) -> None:
        nonlocal score
        issues.append((sev, msg))
        score -= penalty

    # объём по типу материала
    # новые требования действуют для статей с 14.12.2026, старые не переделываем
    import datetime as _dt
    _cut = _dt.datetime(2026, 12, 14, tzinfo=article.date.tzinfo)
    if article.date < _cut:
        bounds = {"note": (700, 2400), "instruction": (3500, 12000), "article": (5000, 22000)}
        low_limit, high_limit = bounds.get(article.kind, bounds["article"])
    else:
        low_limit, high_limit = LENGTH_LIMITS.get(article.kind, LENGTH_LIMITS["article"])
    if chars < low_limit:
        add("high", "коротко для формата %s: %d знаков (нужно %d+)"
            % (article.kind, chars, low_limit), 18)
    elif chars > high_limit:
        add("low", "длинно для формата %s: %d знаков" % (article.kind, chars), 4)

    # структура
    h2 = len(re.findall(r"^## ", body, re.M))
    if h2 < 3 and article.kind != "note":
        add("medium", "мало подзаголовков: %d" % h2, 8)

    # заголовок и описание
    if len(article.title) > 100:
        add("medium", "заголовок длиннее 100 знаков (%d)" % len(article.title), 6)
    if not (40 <= len(article.description) <= 220):
        add("medium", "описание не в диапазоне 40–220 знаков (%d)" % len(article.description), 6)
    if not article.tags:
        add("low", "нет тегов", 3)
    if not article.cover:
        add("medium", "нет обложки", 5)

    # региональные артефакты — и в тексте, и в описании
    for marker in FOREIGN_MARKERS:
        if marker in low or marker in article.description.lower():
            add("high", "чужой регион/валюта: «%s»" % marker, 15)
            break

    # выдуманная арифметика с деньгами
    for pattern in SUSPICIOUS_MONEY:
        if re.search(pattern, low):
            add("high", "подозрительные расчёты с деньгами: /%s/" % pattern[:40], 18)
            break

    # вода и клише
    filler_hits = [f for f in FILLER if f in low]
    if filler_hits:
        add("medium", "клише: " + ", ".join(filler_hits[:3]), 4 * len(filler_hits[:3]))

    # голые утверждения без источника
    claim_hits = [c for c in UNSOURCED_CLAIM if c in low]
    if claim_hits and not re.search(r"https?://|\b[a-z0-9-]+\.(?:ru|com|org|net|io)\b", low):
        add("high", "утверждение без источника: " + ", ".join(claim_hits[:2]), 12)

    # мета-язык
    meta_hits = [m for m in META if m in low]
    if meta_hits:
        add("medium", "мета-язык: " + ", ".join(meta_hits), 6)

    # цифры без единиц
    if re.search(r"\d{3,}(?![ ]?(₽|руб|%|знак|тыс|млн|млрд|мин|час|дн|шт|года|год))", text):
        add("low", "числа без единиц измерения", 2)

    # повторяющиеся абзацы
    seen: dict[str, int] = {}
    for p in paragraphs(body):
        key = re.sub(r"\W+", "", p.lower())[:80]
        if len(key) > 40:
            seen[key] = seen.get(key, 0) + 1
    doubles = [k for k, v in seen.items() if v > 1]
    if doubles:
        add("medium", "повторяются абзацы: %d" % len(doubles), 8)

    # разметка
    if body.count("**") % 2:
        add("high", "незакрытые ** в тексте", 10)
    if re.search(r"\[[^\]]*\]\(\s*\)", body):
        add("medium", "ссылка с пустым адресом", 6)

    # жёсткое правило: цифра без источника — не публикуем
    has_numbers = bool(re.search(r"\d+\s?(₽|руб\.?|%|млрд|млн|тыс\.?)", body))
    has_links = bool(re.search(r"https?://|\b[a-z0-9-]+\.(?:ru|com|org|net|io)\b", low))
    if has_numbers and not has_links:
        if article.kind in ("article", "instruction"):
            add("high", "цифры без ссылки на источник — жёсткое правило", 25)
        else:
            add("medium", "цифры без ссылки на источник (для заметки допустимо)", 8)

    # глубина: конкретика, источники, ограничения, действие
    facts = len(re.findall(
        r"\d[\d\s.,]*\s?(₽|руб\.?|%|тыс|млн|млрд|мин|час|дн|шт|года|лет|км|мм|мАч|ГБ)", body))
    links = len(re.findall(r"https?://|\b[a-z0-9-]+\.(?:ru|com|org|net|io)\b", low))
    limits_words = ("не подходит", "не поможет", "ограничен", "минус", "риск",
                    "плохо работает", "бесполезно", "не стоит")
    action_words = ("сделайте", "проверьте", "начните", "откройте", "попросите",
                    "проверяйте", "сравните", "замерьте", "посчитайте")
    if article.kind != "note":
        if facts < 5:
            add("medium", "мало конкретики: %d фактов с единицами (нужно 5+)" % facts, 8)
        if links < 2:
            add("medium", "мало источников: %d ссылок (нужно 2+)" % links, 8)
        if not any(w in low for w in limits_words):
            add("medium", "нет блока ограничений — где способ не работает", 8)
        if not any(w in low for w in action_words):
            add("medium", "нет практического шага для читателя", 6)

    # обязательные разделы шаблона (доказали лучшие дочитывания)
    if article.kind != "note":
        required = {
            "кому это не подходит": "кому",
            "итог": "## итог",
            "отсылка к следующей статье": "следующий",
        }
        if "не подходит" not in low:
            add("high", "нет раздела «кому это не подходит»", 20)
        if "## итог" not in low:
            add("high", "нет раздела «Итог»", 20)
        if "следующий логичный вопрос" not in low and "следующий разбор" not in low:
            add("medium", "нет отсылки к следующей статье", 10)

    # ремесло: вода, цифры, первоисточники, расчёт (только новые статьи)
    _new_style = article.date >= __import__('datetime').datetime(2026, 12, 14, tzinfo=article.date.tzinfo)
    if _new_style:
        water = ["важно отметить", "в современном мире", "стоит отметить", "не секрет", "как известно", "в заключение", "играет важную роль", "на сегодняшний день"]
        found_water = [w for w in water if w in low]
        if found_water:
            add("medium", "фразы-вода: " + ", ".join(found_water[:3]), 10)

        nums = re.findall(r"\d[\d\s]{0,9}(?:тыс|млн|млрд|руб|%|₽|кв\. м|дн|год|лет|шт)", body) if False else re.findall(r"\d[\d\u00a0\s]{0,9}(?:тыс|млн|млрд|руб|%|₽|кв|дн|год|лет|шт)", body)
        if article.kind != "note" and len(nums) < 8:
            add("high", "мало цифр с единицами: %d (нужно 8+)" % len(nums), 12)

        official = ("gov.ru", "garant.ru", "rg.ru", "cbr.ru", "kremlin.ru", "consultant.ru", "sfr.gov.ru", "nalog.gov.ru", "minpromtorg.gov.ru", "minstroyrf.gov.ru", "gkhnews", "mos.ru", "duma.gov.ru", "rospotrebnadzor.ru", "rospn.gov.ru", "mchs.gov.ru", "gibdd.ru", "playstation.com", "xbox.com", "store.steampowered.com", "rockstargames.com", "pravo.gov.ru", "government.ru", "mintrud.gov.ru", "rosstat.gov.ru", "rkn.gov.ru", "gosuslugi.ru", "rostrud.gov.ru", "minfin.gov.ru", "economy.gov.ru", "мвд.рф", "fssp.gov.ru", "nalog.ru", "gosduma.gov.ru")
        off = sum(1 for u in re.findall(r"https?://[^\s)]+", body) if any(d in u for d in official))
        if article.kind != "note" and off < 3:
            add("medium", "мало первоисточников (официальных): %d (нужно 3+)" % off, 10)

        if article.kind != "note" and not re.search(r"(например|пример|расч[её]т|посчитаем|считаем|если .{0,40} руб)", low):
            add("low", "нет примера или расчёта", 6)

    # ГЛУБИНА и ЛОГИКА — строгие, по структуре, а не по числу слов
    if article.kind != "note" and _new_style:
        low = body.lower()
        words = max(1, len(body.split()))
        sections = len(re.findall(r"^## ", body, re.M))
        # --- глубина: 5 признаков по 20 баллов ---
        rate = lambda wl: sum(low.count(w) for w in wl) * 1000.0 / words
        mech = rate(["механизм", "почему", "причина", "следствие", "за счёт", "из-за", "отсюда"])
        depth = 0
        depth += 20 if mech >= 1.2 else (10 if mech >= 0.6 else 0)
        depth += 20 if re.search(r"(однако|с другой стороны|не всегда|не для всех|риск|ограничен|слабое место|контрпример)", low) else 0
        depth += 20 if re.search(r"(например|пример|расч[её]т|посчитаем|считаем|если .{0,40}(руб|₽|тыс|%))", low) else 0
        depth += 20 if off >= 2 else (10 if off == 1 else 0)
        depth += 20 if ("кому" in low and "подходит" in low) or "где способ не работает" in low or "ограничен" in low else 0
        # --- логика: 5 признаков по 20 баллов ---
        logic = 0
        logic += 20 if sections >= 5 else (10 if sections >= 3 else 0)
        logic += 20 if re.search(r"(поэтому|отсюда|следовательно|в результате|в итоге|это значит)", low) else 0
        logic += 20 if re.search(r"(шаг 1|шаг 2|первый шаг|второй шаг|что делать|порядок действ)", low) else 0
        logic += 20 if "## итог" in low else 0
        logic += 20 if re.search(r"(во-первых|во-вторых|с одной стороны|1\.|2\.)", low) else 0
        if depth < 80:
            add("high", "глубина %d/100 (нужно 80+): механизм %.1f/1000 сл., первоисточников %d" % (depth, mech, off), 15)
        if logic < 80:
            add("high", "логика %d/100 (нужно 80+): разделов %d" % (logic, sections), 15)
        issues.append(("info", "глубина=%d логика=%d" % (depth, logic)))

    return max(0, score), issues


def send_telegram(text: str) -> bool:
    """Отправляет отчёт в Telegram через того же бота, что и публикации."""
    import json
    import socket
    import urllib.parse
    import urllib.request

    env: dict[str, str] = {}
    for path in (ROOT / ".env", ROOT.parent / "tg-ai" / ".env"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    token, chat = env.get("TG_BOT_TOKEN"), env.get("TG_CHAT_ID", "1130324960")
    if not token:
        print("нет TG_BOT_TOKEN — отчёт не отправлен")
        return False

    proxy = None
    for url in ("http://127.0.0.1:10809", "http://127.0.0.1:10808"):
        host, port = url.split("//")[1].split(":")
        try:
            with socket.create_connection((host, int(port)), timeout=1):
                proxy = url
                break
        except OSError:
            continue
    opener = (urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
              if proxy else urllib.request.build_opener())
    data = urllib.parse.urlencode({"chat_id": chat, "text": text,
                                   "parse_mode": "HTML",
                                   "disable_web_page_preview": "true"}).encode()
    try:
        with opener.open("https://api.telegram.org/bot%s/sendMessage" % token, data=data, timeout=30) as resp:
            return bool(json.loads(resp.read().decode("utf-8", "replace")).get("ok"))
    except Exception as exc:  # noqa: BLE001
        print("не удалось отправить: %s" % exc)
        return False


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    days = int(args[args.index("--days") + 1]) if "--days" in args else (
        2 if "--telegram" in args else None)
    fail_under = int(args[args.index("--fail-under") + 1]) if "--fail-under" in args else None

    articles = build.load_articles()
    if days:
        since = datetime.now(build.MSK) - timedelta(days=days)
        articles = [a for a in articles if a.date >= since]

    rows = []
    for a in articles:
        score, issues = check(a)
        rows.append((score, a, issues))
    rows.sort(key=lambda r: r[0])

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Проверка качества статей", "",
             "Дата: " + datetime.now().strftime("%d.%m.%Y %H:%M"), "",
             "| Оценка | Статья | Проблемы |", "|---|---|---|"]
    for score, a, issues in rows:
        short = "; ".join("%s: %s" % (sev, msg) for sev, msg in issues[:4]) or "—"
        lines.append("| %d | %s | %s |" % (score, a.title[:60], short))
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if "--telegram" in args:
        avg = sum(r[0] for r in rows) / max(1, len(rows))
        msg = ["<b>Качество статей</b> · " + datetime.now().strftime("%d.%m %H:%M"),
               "Статей за период: %d, средняя оценка: %.1f" % (len(rows), avg)]
        if rows:
            msg.append("\n<b>Худшие три:</b>")
            for score, a, issues in rows[:3]:
                msg.append("\n%d/100 — %s" % (score, a.title[:70]))
                for sev, text in issues[:3]:
                    msg.append("  • [%s] %s" % (sev, text))
        else:
            msg.append("\nЗа период статей не было.")
        sent = send_telegram("\n".join(msg))
        print("telegram:", "отправлено" if sent else "не отправлено")
        if not sent:
            sys.exit(2)

    print("проверено статей: %d" % len(rows))
    print("средняя оценка: %.1f" % (sum(r[0] for r in rows) / max(1, len(rows))))
    print()
    for score, a, issues in rows[:12]:
        print("%3d  %-58s %s" % (score, a.title[:58], a.slug))
        for sev, msg in issues[:5]:
            print("       [%s] %s" % (sev, msg))
    below = [r for r in rows if r[0] < (fail_under or 0)]
    print("\nотчёт: reports/quality.md")
    if fail_under and below:
        print("ниже порога %d: %d статей" % (fail_under, len(below)))
        sys.exit(1)


if __name__ == "__main__":
    main()
