#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пересчитывает актуальные цифры в PROJECT-STRUCTURE.md.

    python scripts/structure_stats.py            # обновить блок «Актуально»
    python scripts/structure_stats.py --print    # только показать

Блок между маркерами <!-- STATS:START --> и <!-- STATS:END --> генерируется
из живых данных: статьи, рубрики, банк тем, очередь Дзена, официальные домены,
капча, монетизация. Запускать после изменений контента/очереди —
цифры в документе больше не устаревают.
"""
from __future__ import annotations

import json
import pathlib
import sys
from collections import Counter
from datetime import date, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

DOC = ROOT / "PROJECT-STRUCTURE.md"
START = "<!-- STATS:START -->"
END = "<!-- STATS:END -->"


def _read_json(path: pathlib.Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def compute() -> str:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import build
    from official_sources import OFFICIAL

    arts = build.load_articles()
    kinds = Counter(a.kind for a in arts)
    rubrics = Counter(a.rubric for a in arts)
    today = date.today().isoformat()
    today_n = sum(1 for a in arts if a.date.strftime("%Y-%m-%d") == today)

    site = _read_json(ROOT / "site.config.json", {})
    titles = {r["slug"]: r.get("title") or r["slug"] for r in site.get("rubrics", [])}
    rub_line = " · ".join(f"{titles.get(slug, slug)} {n}" for slug, n in rubrics.most_common())

    plan = _read_json(ROOT / "content-plan.json", {"topics": []})
    topics = plan.get("topics", [])
    st = Counter(t.get("status") for t in topics)
    news_new = sum(1 for t in topics if t.get("rubric") == "novosti" and t.get("status") == "new")

    queue = _read_json(ROOT / "dzen-manual" / "queue.json", [])
    pj = _read_json(ROOT / "dzen-manual" / "published.json", [])
    if isinstance(pj, list):
        pub = {x.get("pubid") for x in pj if isinstance(x, dict)}
    elif isinstance(pj, dict):
        pub = set(pj.keys())
    else:
        pub = set()
    rework = _read_json(ROOT / "dzen-manual" / "rework.json", [])
    rw = {x.get("pubid") for x in rework if isinstance(x, dict)}
    ready = [r for r in queue if r.get("pubid") and r.get("pubid") not in pub
             and r.get("pubid") not in rw
             and r.get("status") not in ("deleted", "skip", "published")]
    # счётчики — ровно те, что использует публикатор (dzen_publish_api.queue_remaining)
    try:
        import dzen_publish_api as _dp
        rem = _dp.queue_remaining()
        q_total, q_pub = rem["total"], rem["published"]
        q_ready, q_rework, q_dead = rem["ready"], rem["rework"], rem["dead"]
    except Exception:
        q_total, q_pub = len(queue), len(pub)
        q_ready, q_rework = len(ready), len(rework)
        q_dead = sum(1 for r in queue if r.get("status") in ("deleted", "skip"))
    ready_rub = Counter(r.get("rubric") for r in ready)
    ready_line = " · ".join(f"{titles.get(s, s)} {n}" for s, n in ready_rub.most_common())

    captcha = _read_json(ROOT / "dzen-manual" / "captcha_state.json", {})
    captcha_state = captcha.get("state", "нет файла")

    monetization = "нет данных"
    mh = ROOT / "analytics" / "monetization_history.jsonl"
    if mh.exists():
        lines = [x for x in mh.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        if lines:
            try:
                last = json.loads(lines[-1])
                monetization = f"{last.get('have', '?')} из 30 ч (осталось {last.get('remaining', '?')})"
            except Exception:
                pass

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    lines = [
        START,
        "",
        "## Актуально",
        "",
        "```",
        f"срез: {now} МСК (обновлено scripts/structure_stats.py)",
        f"статей {len(arts)}: article {kinds.get('article', 0)} · instruction {kinds.get('instruction', 0)} · note {kinds.get('note', 0)}",
        f"рубрики: {rub_line}",
        f"за сегодня ({today}): {today_n} материалов",
        f"банк тем: {len(topics)} (done {st.get('done', 0)}, new {st.get('new', 0)}), новостных новых — {news_new}",
        f"очередь Дзена: всего {q_total} · опубликовано {q_pub} · готовы {q_ready} · rework {q_rework} · исключено {q_dead}",
        f"готовые по рубрикам: {ready_line or '—'}",
        f"официальных доменов: {len(OFFICIAL)}",
        f"капча: {captcha_state}",
        f"монетизация: {monetization}",
        "```",
        "",
        "Чтобы обновить цифры: `python scripts/structure_stats.py`.",
        "",
        END,
    ]
    return "\n".join(lines)


def main() -> None:
    text = compute()
    if "--print" in sys.argv:
        print(text)
        return
    doc = DOC.read_text(encoding="utf-8")
    if START in doc and END in doc:
        head, rest = doc.split(START, 1)
        _, tail = rest.split(END, 1)
        doc = head + text + tail
    else:
        # первый запуск: вставить блок после заголовка
        first, _, rest = doc.partition("\n")
        doc = first + "\n\n" + text + "\n" + rest
    DOC.write_text(doc, encoding="utf-8")
    print("PROJECT-STRUCTURE.md: блок «Актуально» обновлён")
    print("\n".join(x for x in text.splitlines() if x and not x.startswith(("<!--", "## ", "```")))[:800])


if __name__ == "__main__":
    main()
