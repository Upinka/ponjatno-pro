#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка всех площадок: сайт, Дзен, Telegram-канал.

    python scripts/check_platforms.py            # отчёт в консоль
    python scripts/check_platforms.py --notify   # + короткий отчёт в Telegram

Что проверяет:
  сайт     — доступность, число статей, свежие за сутки
  Дзен     — опубликовано / готово в очереди / последний выход
  Telegram — доступность канала и число постов
  связка   — если за сутки есть статьи, а в Telegram или Дзене нет свежих — сигнал.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402

SITE = "https://ponjatno-pro.ru"
TG_CHANNEL = "https://t.me/s/ponjatnopro"


def http_ok(url: str, timeout: int = 20) -> tuple[bool, int]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PonjatnoProCheck/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return True, getattr(r, "status", 200)
    except Exception:
        return False, 0


def tg_posts() -> tuple[bool, int, str]:
    try:
        req = urllib.request.Request(TG_CHANNEL, headers={"User-Agent": "PonjatnoProCheck/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            html = r.read().decode("utf-8", errors="replace")
        n = len(re.findall(r"tgme_widget_message_wrap", html))
        dates = re.findall(r'datetime="([^"]+)"', html)
        return True, n, (dates[-1] if dates else "")
    except Exception:
        return False, 0, ""


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--notify", action="store_true")
    a = ap.parse_args()

    problems: list[str] = []
    lines: list[str] = []

    arts = build.load_articles()
    today = dt.date.today()
    today_arts = [x for x in arts if x.date.date() == today]
    ok_home, code_home = http_ok(SITE + "/")
    lines.append("Сайт: статей %d, за сегодня %d, доступность %s"
                 % (len(arts), len(today_arts), "ok" if ok_home else "НЕ ОТВЕЧАЕТ"))
    if not ok_home:
        problems.append("сайт не отвечает")

    # Дзен: очередь и публикации
    q = []
    try:
        q = json.loads((ROOT / "dzen-manual" / "queue.json").read_text(encoding="utf-8"))
    except Exception:
        problems.append("не читается queue.json")
    pub = set()
    try:
        pj = json.loads((ROOT / "dzen-manual" / "published.json").read_text(encoding="utf-8"))
        if isinstance(pj, list):
            pub = {x.get("pubid") for x in pj if isinstance(x, dict)}
        elif isinstance(pj, dict):
            pub = set(pj.keys())
    except Exception:
        pass
    ready = [r for r in q if r.get("pubid") and r.get("pubid") not in pub
             and r.get("status") not in ("deleted", "skip")]
    lines.append("Дзен: в очереди %d, опубликовано (по published.json) %d, готовы %d"
                 % (len(q), len(pub), len(ready)))
    if len(ready) < 4:
        problems.append("мало готовых в Дзене: %d" % len(ready))

    # Публикатор: последняя запись «ОПУБЛИКОВАНО» в logs/publish.log
    pub_state = "неизвестно"
    try:
        logp = ROOT / "logs" / "publish.log"
        if logp.exists():
            last_line = ""
            for line in logp.read_text(encoding="utf-8", errors="replace").splitlines():
                if "ОПУБЛИКОВАНО" in line:
                    last_line = line
            if last_line:
                m = re.search(r"\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]", last_line)
                if m:
                    last_pub = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                    hours = (dt.datetime.now() - last_pub).total_seconds() / 3600
                    pub_state = "%.1f ч назад (%s)" % (hours, last_pub.strftime("%d.%m %H:%M"))
                    if 8 <= dt.datetime.now().hour <= 23 and hours > 3:
                        problems.append("публикатор в Дзен молчит %.1f ч — пробую перезапустить" % hours)
                        try:
                            import subprocess as _sp
                            _sp.run(["schtasks", "/run", "/tn", "DzenPublish"], capture_output=True, timeout=30)
                            pub_state += " → перезапущен"
                        except Exception:
                            pub_state += " → перезапуск не удался"
    except Exception as exc:
        pub_state = "ошибка проверки: %s" % str(exc)[:60]
    lines.append("Публикатор: последний выход %s" % pub_state)

    # Telegram
    ok_tg, n_posts, last_date = tg_posts()
    lines.append("Telegram: канал %s, постов в ленте %d, последний %s"
                 % ("ok" if ok_tg else "НЕДОСТУПЕН", n_posts, last_date or "—"))
    if not ok_tg:
        problems.append("Telegram-канал не отвечает")

    # Связка: есть статьи за сутки, а в Telegram свежих постов нет
    if today_arts and ok_tg:
        if last_date:
            try:
                ld = dt.datetime.fromisoformat(last_date.replace("Z", "+00:00"))
                if (dt.datetime.now(dt.timezone.utc) - ld).total_seconds() > 36 * 3600:
                    problems.append("в Telegram нет постов более 36 часов")
            except Exception:
                pass
        else:
            problems.append("в Telegram не найдено постов")

    print("\n".join(lines))
    if problems:
        print("\nВНИМАНИЕ:")
        for p in problems:
            print("  - " + p)
    else:
        print("\nВсе площадки на месте, замечаний нет.")

    if a.notify:
        text = "Проверка площадок\n" + "\n".join(lines)
        if problems:
            text += "\n\nВНИМАНИЕ:\n" + "\n".join("• " + p for p in problems)
        import subprocess
        subprocess.run([sys.executable, "scripts/tg_report.py", "--message", text],
                       cwd=str(ROOT), capture_output=True, text=True)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
