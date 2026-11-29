#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Постепенная публикация партии (34 статьи) в Telegram-канал → Дзен.

Берёт материалы, которые ещё не отправлялись, и публикует по 1–2 за запуск
полным текстом. Учёт отправленного — в dzen-manual/sent.json.

    python scripts/publish_batch.py                 # 1 статья
    python scripts/publish_batch.py --count 2
    python scripts/publish_batch.py --dry-run
    python scripts/publish_batch.py --status
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SENT = ROOT / "dzen-manual" / "sent.json"
CHANNEL = "-1005936256478"

sys.path.insert(0, str(ROOT / "scripts"))
import publish_to_channel as pub  # noqa: E402


def load_sent() -> dict:
    if SENT.exists():
        return json.loads(SENT.read_text(encoding="utf-8"))
    return {}


def save_sent(data: dict) -> None:
    SENT.parent.mkdir(parents=True, exist_ok=True)
    SENT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def candidates() -> list:
    sys.path.insert(0, str(ROOT))
    import build  # noqa: E402

    articles = [a for a in build.load_articles() if a.feed_exclude]
    return sorted(articles, key=lambda a: a.date, reverse=True)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    sent = load_sent()
    todo = [a for a in candidates() if a.slug not in sent]

    if "--status" in args:
        print("отправлено: %d, осталось: %d" % (len(sent), len(todo)))
        for a in todo[:5]:
            print("  след:", a.slug, "|", a.title[:60])
        return

    count = int(args[args.index("--count") + 1]) if "--count" in args else 1
    dry_run = "--dry-run" in args
    env = pub.load_env()
    token = env.get("TG_BOT_TOKEN")
    channel = args[args.index("--channel") + 1] if "--channel" in args else (
        env.get("TG_CHANNEL_ID") or CHANNEL)

    if not todo:
        print("партия закончилась: всё отправлено (%d)" % len(sent))
        return

    for a in todo[:count]:
        article = pub.parse_article(a.slug)
        text, truncated = pub.build_full(article)
        print("→", a.slug, "| %d знаков%s" % (len(text), ", усечено" if truncated else ""))
        if dry_run:
            print(text[:300] + "…\n")
            continue
        if not token:
            print("нет TG_BOT_TOKEN")
            sys.exit(2)
        result, used, problems = pub.publish_checked(token, channel, article)
        print("   картинок:", used)
        if problems:
            print("   ПРОБЛЕМЫ:")
            for item in problems:
                print("     -", item)
            sys.exit(1)
        if result.get("ok") and not problems:
            message_id = result["result"].get("message_id")
            sent[a.slug] = {
                "at": datetime.now().isoformat(timespec="seconds"),
                "message_id": message_id,
            }
            save_sent(sent)
            print("   отправлено, message_id =", message_id)
        else:
            print("   ошибка:", str(result.get("error"))[:200])
            sys.exit(1)

    print("осталось в партии:", len(todo) - (0 if dry_run else min(count, len(todo))))


if __name__ == "__main__":
    main()
