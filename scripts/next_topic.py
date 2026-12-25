#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Выбор следующей темы для ежедневной публикации.

    python scripts/next_topic.py --peek     # показать тему, ничего не менять
    python scripts/next_topic.py --take     # взять тему и отметить in_progress
    python scripts/next_topic.py --stats    # сколько тем осталось по рубрикам
    python scripts/next_topic.py --done SLUG  # отметить готовой

Темы хранятся в content-plan.json, статусы: new → in_progress → done.
"""


from __future__ import annotations

import json
import re
import sys
import pathlib
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "content-plan.json"
CONTENT = ROOT / "content"


def load() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def save(plan: dict) -> None:
    plan["updated"] = datetime.now().isoformat(timespec="seconds")
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def existing_slugs() -> set[str]:
    return {p.stem for p in CONTENT.rglob("*.md")}


def pick(plan: dict) -> dict | None:
    used = existing_slugs()
    candidates = []
    for topic in plan["topics"]:
        if topic["status"] != "new":
            continue
        if topic["slug"] in used:
            topic["status"] = "done"
            continue
        candidates.append(topic)
    ordered = by_priority(candidates)
    return ordered[0] if ordered else None


# сначала актуальные (тренд, сезон), потом вечнозелёные
TAG_PRIORITY = {"trend": 0, "season": 0, "evergreen": 1}


def by_priority(topics: list) -> list:
    return sorted(topics, key=lambda x: TAG_PRIORITY.get(x.get("tag", "evergreen"), 1))


RUBRICS = ["rabota-i-dohod", "ii-instrumenty", "dom-i-byt", "karta-i-put", "igry", "novyj-god", "novosti", "muzyka"]
SLOT_OFFSET = {"morning": 0, "midday": 1, "evening": 2}


def recent_rubric_counts(days: int = 3) -> dict:
    """Сколько материалов вышло по каждой рубрике за последние дни."""
    from datetime import datetime, timedelta
    counts = {r: 0 for r in RUBRICS}
    tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(tz) - timedelta(days=days)
    import re as _re
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent / "content"
    for path in root.rglob("*.md"):
        rubric = path.parent.name
        if rubric not in counts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^date:\s*(\S+)", text, re.M)
        if not m:
            continue
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=tz)
        if when >= cutoff:
            counts[rubric] += 1
    return counts




def recent_rubric_counts(days: int = 3) -> dict:
    """Сколько материалов вышло по каждой рубрике за последние дни."""
    from datetime import datetime, timedelta
    counts = {r: 0 for r in RUBRICS}
    tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(tz) - timedelta(days=days)
    import re as _re
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent / "content"
    for path in root.rglob("*.md"):
        rubric = path.parent.name
        if rubric not in counts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^date:\s*(\S+)", text, re.M)
        if not m:
            continue
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=tz)
        if when >= cutoff:
            counts[rubric] += 1
    return counts




def recent_rubric_counts(days: int = 3) -> dict:
    """Сколько материалов вышло по каждой рубрике за последние дни."""
    from datetime import datetime, timedelta
    counts = {r: 0 for r in RUBRICS}
    tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(tz) - timedelta(days=days)
    import re as _re
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent / "content"
    for path in root.rglob("*.md"):
        rubric = path.parent.name
        if rubric not in counts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^date:\s*(\S+)", text, re.M)
        if not m:
            continue
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=tz)
        if when >= cutoff:
            counts[rubric] += 1
    return counts




def recent_rubric_counts(days: int = 3) -> dict:
    """Сколько материалов вышло по каждой рубрике за последние дни."""
    from datetime import datetime, timedelta
    counts = {r: 0 for r in RUBRICS}
    tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(tz) - timedelta(days=days)
    import re as _re
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent / "content"
    for path in root.rglob("*.md"):
        rubric = path.parent.name
        if rubric not in counts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^date:\s*(\S+)", text, re.M)
        if not m:
            continue
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=tz)
        if when >= cutoff:
            counts[rubric] += 1
    return counts




def recent_rubric_counts(days: int = 3) -> dict:
    """Сколько материалов вышло по каждой рубрике за последние дни."""
    from datetime import datetime, timedelta
    counts = {r: 0 for r in RUBRICS}
    tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(tz) - timedelta(days=days)
    import re as _re
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent / "content"
    for path in root.rglob("*.md"):
        rubric = path.parent.name
        if rubric not in counts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^date:\s*(\S+)", text, re.M)
        if not m:
            continue
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=tz)
        if when >= cutoff:
            counts[rubric] += 1
    return counts




def _load_config() -> tuple[dict, dict]:
    """Веса рубрик и даты усиленного режима из rubric-weights.json."""
    cfg_path = ROOT / "rubric-weights.json"
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        slots = data.get("slots") or {}
        if not slots:
            raise ValueError("пустой slots")
        boost = data.get("weekend_boost") or {}
        if boost and not (boost.get("dates") and boost.get("slots")):
            raise ValueError("weekend_boost без dates/slots")
        return slots, boost
    except Exception as exc:
        print("не прочитан rubric-weights.json (%s) — резервные веса" % exc, file=sys.stderr)
        return ({
            "morning": ["dom-i-byt", "dom-i-byt", "rabota-i-dohod"],
            "midday": ["dom-i-byt", "rabota-i-dohod", "dom-i-byt"],
            "evening": ["igry", "igry", "dom-i-byt"],
        }, {})


SLOT_RUBRIC_WEIGHTS, WEEKEND_BOOST = _load_config()


def is_weekend_boost(today: date) -> bool:
    """Усиленный новогодний режим действует только в даты из конфига."""
    return today.isoformat() in (WEEKEND_BOOST.get("dates") or [])


def weights_for_slot(slot: str, today: date) -> list[str]:
    """Список рубрик слота: на выходные 26–27.12 — новогодний override."""
    weights = list(SLOT_RUBRIC_WEIGHTS.get(slot, ["igry"]))
    if is_weekend_boost(today):
        weights = list((WEEKEND_BOOST.get("slots") or {}).get(slot, weights))
    return weights

def rubric_for_slot(slot: str, today: date, offset: int = 0) -> str:
    """Рубрика слота с приоритетом игр и учётом того, что давно не выходило.

    У игр приоритет (лучше всего читаются), остальные рубрики получают
    свой слот, чтобы канал не превратился в один раздел.
    """
    counts = recent_rubric_counts(3)
    weights = weights_for_slot(slot, today)

    # не больше двух игровых материалов в день
    if slot == "evening":
        earlier = [rubric_for_slot(s, today) for s in ("morning", "midday")]
        if earlier.count("igry") >= 2:
            order = sorted((r for r in RUBRICS if r != "igry"), key=lambda r: counts.get(r, 0))
            return order[today.toordinal() % len(order)]

    # offset — сколько тем в этом слоте уже взято сегодня. Порядок дня:
    # новости → дом и быт → работа → Новый год → ИИ → игры → повтор.
    idx = offset % len(weights)
    preferred = weights[idx]
    # приоритет соблюдаем всегда; ограничение — не больше 2 игр в день выше
    return preferred
    # если приоритетная рубрика уже часто выходила, берём наименее занятую

def pick_for_rubric(plan: dict, rubric: str) -> dict | None:
    used = existing_slugs()
    candidates = []
    for topic in plan["topics"]:
        if topic["status"] != "new":
            continue
        if topic["slug"] in used:
            topic["status"] = "done"
            continue
        if topic["rubric"] == rubric:
            candidates.append(topic)
    ordered = by_priority(candidates)
    return ordered[0] if ordered else None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    plan = load()

    if "--schedule" in args:
        from datetime import timedelta as _td
        bad = set()
        for cfg in [SLOT_RUBRIC_WEIGHTS] + [WEEKEND_BOOST.get("slots") or {}]:
            for v in cfg.values():
                bad.update(set(v) - set(RUBRICS))
        if bad:
            print("ВЕСА ССЫЛАЮТСЯ НА НЕИЗВЕСТНЫЕ РУБРИКИ:", ", ".join(sorted(bad)))
        print("Расписание рубрик (веса из rubric-weights.json; смещения — как в --slot):")
        for i in range(7):
            d = date.today() + _td(days=i)
            wd = "пн вт ср чт пт сб вс".split()[d.weekday()]
            mark = "  ← усиленный новогодний выпуск" if is_weekend_boost(d) else ""
            print("  %s %s%s" % (d.strftime("%d.%m"), wd, mark))
            for slot, label in (("morning", "утро"), ("midday", "день"), ("evening", "вечер")):
                weights = weights_for_slot(slot, d)
                picks = [rubric_for_slot(slot, d, offset=o) for o in range(len(weights))]
                print("      %-5s %s" % (label, " → ".join(picks)))
        return

    if "--stats" in args:
        total = len(plan["topics"])
        by_status: dict[str, int] = {}
        by_rubric: dict[str, int] = {}
        for t in plan["topics"]:
            by_status[t["status"]] = by_status.get(t["status"], 0) + 1
            if t["status"] == "new":
                by_rubric[t["rubric"]] = by_rubric.get(t["rubric"], 0) + 1
        print("Всего тем: %d" % total)
        print("По статусам: " + ", ".join("%s=%d" % kv for kv in sorted(by_status.items())))
        print("Осталось new по рубрикам:")
        for rubric, count in sorted(by_rubric.items(), key=lambda kv: -kv[1]):
            print("  %-16s %d" % (rubric, count))
        return

    if "--done" in args:
        slug = args[args.index("--done") + 1]
        for t in plan["topics"]:
            if t["slug"] == slug:
                t["status"] = "done"
                save(plan)
                print("отмечено done: " + slug)
                return
        raise SystemExit("Тема не найдена: " + slug)

    if "--current" in args:
        current = next((t for t in plan["topics"] if t["status"] == "in_progress"), None)
        if current is None:
            print("Нет темы в работе. Возьмите новую: --take")
            sys.exit(4)
        print(json.dumps(current, ensure_ascii=False, indent=2))
        return

    if "--rubric" in args:
        want = args[args.index("--rubric") + 1]
        today = date.today()
        topic = pick_for_rubric(plan, want)
        if topic is None:
            print("Тем в рубрике %s не осталось — пополните content-plan.json" % want)
            sys.exit(2)
        topic["status"] = "in_progress"
        topic["taken_at"] = datetime.now().isoformat(timespec="seconds")
        topic["slot"] = "news"
        topic["day"] = today.isoformat()
        save(plan)
        print(json.dumps(topic, ensure_ascii=False, indent=2))
        return

    if "--slot" in args:
        slot = args[args.index("--slot") + 1]
        if slot not in SLOT_OFFSET:
            raise SystemExit("Слот должен быть morning, midday или evening")
        today = date.today()
        _taken = sum(1 for _t in plan["topics"]
                     if _t.get("day") == today.isoformat() and _t.get("slot") == slot)
        rubric = rubric_for_slot(slot, today, offset=_taken)
        topic = pick_for_rubric(plan, rubric)
        if topic is None:
            topic = pick(plan)
            if topic is None:
                print("Тем не осталось — пополните content-plan.json")
                sys.exit(2)
            print("ВНИМАНИЕ: в рубрике %s темы закончились, взята %s"
                  % (rubric, topic["rubric"]), file=sys.stderr)
        topic["status"] = "in_progress"
        topic["taken_at"] = datetime.now().isoformat(timespec="seconds")
        topic["slot"] = slot
        topic["day"] = today.isoformat()
        save(plan)
        print(json.dumps(topic, ensure_ascii=False, indent=2))
        return

    topic = pick(plan)
    if topic is None:
        print("Тем не осталось — пополните content-plan.json")
        sys.exit(2)

    if "--take" in args and "--peek" not in args:
        topic["status"] = "in_progress"
        topic["taken_at"] = datetime.now().isoformat(timespec="seconds")
        save(plan)

    print(json.dumps(topic, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
