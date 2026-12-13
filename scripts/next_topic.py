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


RUBRICS = ["rabota-i-dohod", "ii-instrumenty", "dom-i-byt", "karta-i-put", "igry"]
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


SLOT_RUBRIC_WEIGHTS = {
    # основа — быт и деньги (дают дочитывания и подписки),
    # вечер — игры (дают охват), утро — тренды и спорные поводы
    "morning": ["dom-i-byt", "dom-i-byt", "rabota-i-dohod", "dom-i-byt"],
    "midday": ["dom-i-byt", "rabota-i-dohod", "dom-i-byt", "dom-i-byt"],
    "evening": ["igry", "igry", "dom-i-byt", "igry"],
}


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


SLOT_RUBRIC_WEIGHTS = {
    # по факту просмотров сильнее всего выстреливают:
    # ЖКХ и деньги в квартире (18 448 показов) и гайды по GTA (1 400–2 200)
    "morning": ["dom-i-byt", "igry", "rabota-i-dohod", "karta-i-put"],
    "midday": ["igry", "dom-i-byt", "igry", "rabota-i-dohod"],
    "evening": ["igry", "dom-i-byt", "karta-i-put", "igry"],
}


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


SLOT_RUBRIC_WEIGHTS = {
    # в фокусе: игры (лучший охват) и деньги (острые поводы января-2027);
    # музыка выведена из слотов — самый низкий интерес, темы остаются в банке
    "morning": ["igry", "rabota-i-dohod", "karta-i-put", "igry"],
    "midday": ["igry", "rabota-i-dohod", "dom-i-byt", "igry"],
    "evening": ["igry", "rabota-i-dohod", "ii-instrumenty", "igry"],
}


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


SLOT_RUBRIC_WEIGHTS = {
    # декабрь 2026: в фокусе игровое железо и цены, деньги (налоги, вклады,
    # контроль переводов с 01.01.2027), зимняя дорога и техника
    "morning": ["igry", "rabota-i-dohod", "karta-i-put", "dom-i-byt"],
    "midday": ["rabota-i-dohod", "igry", "dom-i-byt", "igry"],
    "evening": ["igry", "rabota-i-dohod", "igry", "karta-i-put"],
}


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


SLOT_RUBRIC_WEIGHTS = {
    # игры — приоритетное направление: два слота из трёх
    "morning": ["igry", "ii-instrumenty", "igry", "karta-i-put"],
    "midday": ["igry", "igry", "dom-i-byt", "igry"],
    "evening": ["igry", "igry", "rabota-i-dohod", "igry"],
}


def rubric_for_slot(slot: str, today: date) -> str:
    """Рубрика слота с приоритетом игр и учётом того, что давно не выходило.

    У игр приоритет (лучше всего читаются), остальные рубрики получают
    свой слот, чтобы канал не превратился в один раздел.
    """
    counts = recent_rubric_counts(3)
    weights = SLOT_RUBRIC_WEIGHTS.get(slot, ["igry"])

    # не больше двух игровых материалов в день
    if slot == "evening":
        earlier = [rubric_for_slot(s, today) for s in ("morning", "midday")]
        if earlier.count("igry") >= 2:
            order = sorted((r for r in RUBRICS if r != "igry"), key=lambda r: counts.get(r, 0))
            return order[today.toordinal() % len(order)]

    idx = (today.toordinal() + SLOT_OFFSET[slot]) % len(weights)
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

    if "--slot" in args:
        slot = args[args.index("--slot") + 1]
        if slot not in SLOT_OFFSET:
            raise SystemExit("Слот должен быть morning, midday или evening")
        today = date.today()
        rubric = rubric_for_slot(slot, today)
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