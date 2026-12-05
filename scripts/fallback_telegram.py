#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Резервный канал: если Дзен недоступен (сессия истекла), публикуем в Telegram.

    python scripts/fallback_telegram.py            — один материал
    python scripts/fallback_telegram.py --dry-run
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SENT = ROOT / "dzen-manual" / "tg_fallback.json"
sys.path.insert(0, str(ROOT / "scripts"))
import publish_to_channel as tg  # noqa: E402


def load_sent() -> dict:
    if SENT.exists():
        try:
            return json.loads(SENT.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def save_sent(data: dict) -> None:
    SENT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pick() -> str | None:
    """Берём свежую статью с сайта, ещё не отправленную в Telegram."""
    sys.path.insert(0, str(ROOT))
    import build  # noqa: E402

    sent = load_sent()
    since = datetime.now(build.MSK) - timedelta(days=4)
    articles = [a for a in build.load_articles() if a.date >= since]
    articles.sort(key=lambda a: a.date, reverse=True)
    for a in articles:
        if a.slug not in sent:
            return a.slug
    return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    slug = pick()
    if not slug:
        print("резерв: свежих материалов нет")
        return
    if "--dry-run" in sys.argv:
        print("резерв отправил бы:", slug)
        return

    article = tg.parse_article(slug)
    payload, _ = tg.build_full(article)
    env = tg.load_env()
    token = env.get("TG_BOT_TOKEN")
    channel = env.get("TG_CHANNEL_ID") or "-1005936256478"
    if not token:
        print("резерв: нет TG_BOT_TOKEN")
        return
    result, used = tg.publish_article(token, channel, article)
    if result.get("ok"):
        data = load_sent()
        data[slug] = {"at": datetime.now().isoformat(timespec="seconds"), "images": used}
        save_sent(data)
        print("резерв: отправлено в Telegram —", slug)
        subprocess.run([sys.executable, "scripts/tg_report.py", "--message",
                        "📨 Дзен недоступен (сессия). Материал ушёл в Telegram-канал: " + article["title"]],
                       cwd=ROOT)
    else:
        print("резерв: ошибка отправки", str(result.get("error"))[:200])


if __name__ == "__main__":
    main()
