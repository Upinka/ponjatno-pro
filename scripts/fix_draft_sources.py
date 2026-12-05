#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Дописывает в живой черновик блок «Источники» с ссылками из статьи сайта.

    python scripts/fix_draft_sources.py 6b13466a2680b012bd68b363 [...]

Нужно, когда черновик пришёл без URL источников: проверка очереди считает
цифры без источника поводом отправить материал на доработку.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import cdp  # noqa: E402
import dzen_publish_api as m  # noqa: E402
import dzen_match as dm  # noqa: E402


def source_lines(md_body: str) -> list[str]:
    match = re.search(r"^##\s+Источники\s*$(.*?)(?=^##\s|\Z)", md_body, re.M | re.S)
    out = []
    if match:
        for line in match.group(1).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            line = re.sub(r"^\d+[.)]\s*", "", line)
            link = re.search(r"\[([^\]]+)\]\((https?://[^)]+)\)", line)
            if link:
                rest = line[link.end():].strip(" —-–")
                out.append("%s — %s%s" % (link.group(1), link.group(2),
                                          (" — " + rest) if rest else ""))
            elif line.startswith("- ") and "http" in line:
                out.append(line[2:])
        if out:
            return out
    # запасной путь: все ссылки из тела статьи (по порядку, без повторов)
    seen = set()
    for link in re.finditer(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", md_body):
        url = link.group(2)
        if url in seen:
            continue
        seen.add(url)
        out.append("%s — %s" % (link.group(1), url))
    return out


def main() -> None:
    pids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not pids:
        raise SystemExit("нужны pubid")
    t = m.tab()
    articles = dm.load_articles()
    drafts = json.loads(m.DRAFTS.read_text(encoding="utf-8"))
    cards = {d.get("pubid"): d for d in drafts}
    queue = m.load_queue()

    for pid in pids:
        pub, _, _ = m.get_publication(t, pid)
        if not pub:
            print("нет черновика:", pid)
            continue
        content = pub.get("content") or {}
        preview = content.get("preview") or {}
        title = (preview.get("title") or "").strip()
        state = json.loads((content.get("articleContent") or {}).get("contentState") or "{}")
        blocks = state.get("blocks") or []
        text = "\n".join(str(b.get("text") or "") for b in blocks)
        if re.search(r"https?://", text):
            print("%s: ссылки уже есть — пропуск" % pid[:12])
            continue
        art = dm.match(title, articles)
        if not art:
            print("%s: не нашёл статью — пропуск" % pid[:12])
            continue
        md = (ROOT / art["path"]).read_text(encoding="utf-8")
        body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", md, count=1, flags=re.S)
        lines = source_lines(body)
        if not lines:
            print("%s: в статье нет блока «Источники» — пропуск" % pid[:12])
            continue
        blocks.append({"key": "src" + pid[-3:], "text": "Источники", "type": "header-two",
                       "depth": 0, "inlineStyleRanges": [], "entityRanges": [], "data": {}})
        for i, line in enumerate(lines, 1):
            blocks.append({"key": "s%s%02d" % (pid[-2:], i), "text": line, "type": "unstyled",
                           "depth": 0, "inlineStyleRanges": [], "entityRanges": [], "data": {}})
        new_state = {"blocks": blocks, "entityMap": state.get("entityMap") or {}}
        res = m.update_content(t, pid, pub, preview=preview, content_state=new_state)
        if res.get("status") != 200:
            print("%s: сохранение не удалось: %s" % (pid[:12], str(res.get("body"))[:150]))
            continue
        print("%s: добавлено источников %d" % (pid[:12], len(lines)))
        new_text = "\n".join(str(b.get("text") or "") for b in blocks)
        card = cards.get(pid) or {"pubid": pid}
        card.update({"text": new_text, "chars": len(new_text), "blocks": len(blocks)})
        cards[pid] = card
        for row in queue:
            if row.get("pubid") == pid:
                row["chars"] = len(new_text)

    m.save_queue(queue)
    m.DRAFTS.write_text(json.dumps(list(cards.values()), ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print("готово")


if __name__ == "__main__":
    main()
