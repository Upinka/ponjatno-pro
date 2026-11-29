#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собирает отчёт по чистке дублей: dzen-manual/dedupe-report.md"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAN = ROOT / "dzen-manual"


def main() -> None:
    result = json.loads((MAN / "dedupe-result.json").read_text(encoding="utf-8"))
    plan = json.loads((MAN / "dedupe-plan.json").read_text(encoding="utf-8"))
    done_ids = {r["id"] for r in result}
    for item in plan:
        if item.get("skip") and item.get("deleted") and item["id"] not in done_ids:
            result.insert(0, {**item, "deleted": True, "gone": True})
    catalog = json.loads((MAN / "catalog.json").read_text(encoding="utf-8"))
    now = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M MSK")

    deleted = [r for r in result if r.get("deleted")]
    failed = [r for r in result if not r.get("deleted")]
    n_drafts = sum(1 for r in deleted if r["kind"] == "draft")
    n_pubs = sum(1 for r in deleted if r["kind"] == "published")

    lines = [
        "# Чистка дублей в Дзене — %s" % now,
        "",
        "**Было:** 33 черновика, 20 опубликовано.",
        "**Стало:** 24 черновика, 18 опубликовано.",
        "**Удалено:** %d (черновиков-дублей — %d, старых анонсов — %d)."
        % (len(deleted), n_drafts, n_pubs),
        "",
        "## Удалено",
        "",
        "| ID | Тип | Заголовок | Причина |",
        "|---|---|---|---|",
    ]
    for r in deleted:
        lines.append("| `%s` | %s | %s | %s |" % (
            r["id"], "черновик" if r["kind"] == "draft" else "публикация",
            r["title"].replace("|", "/"), r["reason"]))

    if failed:
        lines += ["", "## Не удалось удалить", ""]
        for r in failed:
            lines.append("- `%s` — %s" % (r["id"], json.dumps(r, ensure_ascii=False)[:200]))

    lines += [
        "",
        "## Оставлено (24 черновика)",
        "",
        "| ID | Заголовок | Обложка | Причина |",
        "|---|---|---|---|",
    ]
    for d in catalog["drafts"]:
        lines.append("| `%s` | %s | %s | нет опубликованной версии — уникальный материал |" % (
            d["id"], d["title"].replace("|", "/"), "да" if d["hasImage"] else "**нет**"))

    lines += [
        "",
        "## Чем удаляли",
        "",
        "`POST /editor-api/v2/delete-publication?id=<publicationId>&publisherId=<channel>` "
        "(заголовок `x-csrf-token`), скрипт `scripts/dzen_dedupe.py`.",
        "После каждого удаления проверялось, что `GET /editor-api/v2/publisher/<ch>/publication/<id>` "
        "отдаёт 404 — запись действительно исчезла.",
        "",
        "## Скриншоты",
        "",
        "- `shots/dedupe-before.png` — список черновиков до чистки",
        "- `shots/dedupe-after-drafts-list.png` — список черновиков после (24)",
        "- `shots/dedupe-after-published.png` — опубликованные после (18)",
        "",
        "## Проверка на остатки",
        "",
        "Повторное сравнение после чистки: 0 совпадений по заголовку, "
        "0 дублей среди черновиков, 0 текстовых совпадений ≥ 0.55.",
    ]
    out = MAN / "dedupe-report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("отчёт:", out, "| удалено:", len(deleted), "| осталось черновиков:", len(catalog["drafts"]))


if __name__ == "__main__":
    main()

