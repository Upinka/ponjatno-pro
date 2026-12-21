#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Агент по рекламе «Понятно про».

Читает настройки ads/ads-agent.config.json и статус Admitad, проверяет
контент на рекламные блоки и печатает отчёт. По расписанию — пн 10:15.

    python scripts\\ads_agent.py
    python scripts\\ads_agent.py --telegram
    python scripts\\ads_agent.py --json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = ROOT / "ads" / "ads-agent.config.json"
STATUS = ROOT / "ads" / "admitad-status.json"
GOALS = ROOT / "ads" / "income-goals.json"
INCOME_LOG = ROOT / "ads" / "income-log.jsonl"


def _load(path: pathlib.Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _income_total() -> int:
    """Сумма подтверждённого дохода из ads/income-log.jsonl."""
    total = 0
    try:
        for line in INCOME_LOG.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                total += int(float(json.loads(line).get("amount_rub") or 0))
            except Exception:
                pass
    except Exception:
        pass
    return total


def _articles():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import build
        return build.load_articles()
    except Exception:
        return []


def build_report() -> tuple[str, dict]:
    cfg = _load(CFG, {})
    st = _load(STATUS, {})
    active = st.get("connected") or []
    pending = st.get("on_moderation") or []
    refused = st.get("connection_refused") or []

    arts = _articles()
    ad_arts = [a for a in arts if re.search(r"(?<![a-z0-9])erid\s*[:=]\s*[a-z0-9]{6,}", (a.body_md or "").lower())]
    allowed = set((cfg.get("rubrics") or {}).get("priority") or [])
    forbidden = set((cfg.get("rubrics") or {}).get("forbidden") or [])
    by_rubric = Counter(a.rubric for a in arts if a.rubric in allowed and a.rubric not in forbidden)

    lines = []
    lines.append("Агент по рекламе — отчёт")
    lines.append("настройки: ads/ads-agent.config.json (enabled=%s, auto_publish=%s)"
                 % (cfg.get("enabled"), cfg.get("auto_publish")))
    lines.append("")
    lines.append("Admitad (обновлено %s)" % (st.get("updated_at") or "?"))
    lines.append("  подключено: %d" % len(active))
    for x in active:
        lines.append("    • %s — %s" % (x.get("n"), x.get("rates") or ""))
    lines.append("  на модерации: %d" % len(pending))
    for x in pending:
        lines.append("    • %s — %s" % (x.get("n"), x.get("rates") or ""))
    lines.append("  отказов: %d" % len(refused))
    lines.append("")
    lines.append("Контент")
    lines.append("  статей с рекламным блоком (erid): %d%s"
                 % (len(ad_arts), (" — " + ", ".join(a.slug for a in ad_arts[:5])) if ad_arts else ""))
    lines.append("  рубрики для рекламы: " + ", ".join(sorted(allowed)))
    lines.append("  запрещено: " + ", ".join(sorted(forbidden)))
    lines.append("  статей-кандидатов по рубрикам: " +
                 ", ".join("%s=%d" % (k, v) for k, v in sorted(by_rubric.items())))
    goals = _load(GOALS, {})
    income = _income_total()
    lines.append("")
    lines.append("Цель по доходу (ads/income-goals.json)")
    for s in goals.get("stages", []):
        if s.get("target_rub"):
            mark = "x" if income >= s["target_rub"] else " "
            lines.append("  [%s] этап %s — %s, до %s" % (mark, s.get("stage"), s.get("name"), s.get("deadline")))
    lines.append("  получено по журналу: %d ₽" % income)
    lines.append("")
    lines.append("Что дальше")
    if pending:
        lines.append("  • дождаться модерации: " + ", ".join(x.get("n", "") for x in pending[:5]) +
                     (" …" if len(pending) > 5 else ""))
    if active:
        lines.append("  • для подключённых программ запросить erid и условия у рекламодателя,")
        lines.append("    затем подготовить блок по EDITORIAL §21 (Реклама + ИНН + erid)")
    if not ad_arts:
        lines.append("  • рекламных блоков в статьях пока нет — публиковать нечего")
    lines.append("  • в «Новости» рекламу не ставим")
    info = {"active": len(active), "pending": len(pending), "refused": len(refused),
            "ad_articles": len(ad_arts), "by_rubric": dict(by_rubric)}
    return "\n".join(lines), info


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true", help="отправить отчёт в Telegram-чат")
    ap.add_argument("--json", action="store_true", help="вывести только сводку JSON")
    args = ap.parse_args()
    text, info = build_report()
    if args.json:
        print(json.dumps(info, ensure_ascii=False))
    else:
        print(text)
    if args.telegram:
        try:
            subprocess.run([sys.executable, str(ROOT / "scripts" / "tg_report.py"),
                            "--message", text[:3500]], check=False)
        except Exception as exc:
            print("telegram: ошибка", exc)


if __name__ == "__main__":
    main()
