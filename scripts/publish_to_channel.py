#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация статьи в Telegram-канал, откуда её заберёт @zen_sync_bot.

Два режима:
  full  (по умолчанию) — полный текст статьи одним сообщением (до 4096 знаков)
  short — обложка + заголовок + подводка

В конце любого поста: ссылка на сайт и на канал.

    python publish_to_channel.py --slug <slug> --channel @name
    python publish_to_channel.py --slug <slug> --channel -100... --mode short
    python publish_to_channel.py --slug <slug> --dry-run
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILES = [ROOT / ".env", ROOT.parent / "tg-ai" / ".env"]
SITE_LINK = "https://ponjatno-pro.ru/"
TG_LINK = "https://t.me/ponjatnopro"
TG_TEXT_LIMIT = 4096
TG_CAPTION_LIMIT = 1024
PROXIES = ["http://127.0.0.1:10809", "http://127.0.0.1:10808"]

# хештеги вместо «разделов»: в канале Telegram они работают как фильтр
RUBRIC_TAGS = {
    "rabota-i-dohod": "#работа #доход",
    "ii-instrumenty": "#ии #нейросети",
    "dom-i-byt": "#дом #быт",
    "karta-i-put": "#авто #дача",
    "igry": "#игры",
    "muzyka": "#музыка",
}


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for path in ENV_FILES:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    for key in ("TG_BOT_TOKEN", "TG_CHANNEL_ID"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def make_opener() -> urllib.request.OpenerDirector:
    for url in PROXIES:
        host, port = url.split("//")[1].split(":")
        try:
            with socket.create_connection((host, int(port)), timeout=1):
                return urllib.request.build_opener(
                    urllib.request.ProxyHandler({"http": url, "https": url}))
        except OSError:
            continue
    return urllib.request.build_opener()


def parse_article(slug: str) -> dict:
    sys.path.insert(0, str(ROOT))
    import build  # noqa: E402

    for a in build.load_articles():
        if a.slug == slug:
            return {
                "title": a.title,
                "rubric": a.rubric,
                "lead": a.description,
                "body": build.md_to_html(a.body_md),
                "cover": ROOT / "static" / "covers" / a.cover if a.cover else None,
                "url": "https://ponjatno-pro.ru%s" % a.url_path,
            }
    raise SystemExit("Статья не найдена: " + slug)


def plain(html: str) -> str:
    html = html.replace("</p>", "\n\n").replace("<br>", "\n").replace("<br/>", "\n")
    text = re.sub(r"<h2[^>]*>(.*?)</h2>", r"\n\n\1\n", html, flags=re.S)
    text = re.sub(r"<h3[^>]*>(.*?)</h3>", r"\n\n\1\n", text, flags=re.S)
    text = re.sub(r"<li>(.*?)</li>", r"— \1\n", text, flags=re.S)
    text = re.sub(r"<blockquote[^>]*>(.*?)</blockquote>", r"«\1»", text, flags=re.S)
    text = re.sub(r"<figcaption[^>]*>(.*?)</figcaption>", r"\1", text, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&")
                .replace("&laquo;", "«").replace("&raquo;", "»")
                .replace("&mdash;", "—").replace("&quot;", '"'))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def footer(rubric: str = "") -> str:
    tags = RUBRIC_TAGS.get(rubric, "")
    tag_line = ("\n" + tags + " #понятнопро") if tags else ""
    return "\n\n🌐 Сайт: %s\n✈️ Telegram: %s%s" % (SITE_LINK, TG_LINK, tag_line)


def build_full(article: dict) -> tuple[str, bool]:
    """Полный текст одним сообщением. Возвращает (текст, усечено ли)."""
    body = plain(article["body"])
    tail = footer(article["rubric"]) + "\n\nПодробнее: " + article["url"]
    head = article["title"] + "\n\n"
    budget = TG_TEXT_LIMIT - len(head) - len(tail) - 40
    truncated = len(body) > budget
    if truncated:
        body = body[:budget].rsplit("\n", 1)[0].rstrip() + "\n\n…"
    return head + body + tail, truncated


def build_short(article: dict) -> str:
    start = article["lead"].strip() or plain(article["body"]).split("\n\n")[0]
    caption = "%s\n\n%s%s" % (article["title"], start, footer(article["rubric"]))
    return caption[:TG_CAPTION_LIMIT]


def send_text(token: str, channel: str, text: str, preview: bool = False) -> dict:
    data = urllib.parse.urlencode({
        "chat_id": channel, "text": text,
        "disable_web_page_preview": "false" if preview else "true",
    }).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token,
                                 data=data, method="POST")
    try:
        with make_opener().open(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode("utf-8", "replace")}


def send_photo(token: str, channel: str, image: Path, caption: str) -> dict:
    boundary = "----dshboundary"
    parts: list[bytes] = []
    for name, value in (("chat_id", channel), ("caption", caption)):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                      % (boundary, name, value)).encode("utf-8"))
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"%s\"\r\n"
                  "Content-Type: image/jpeg\r\n\r\n" % (boundary, image.name)).encode("utf-8"))
    parts.append(image.read_bytes())
    parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendPhoto" % token, data=b"".join(parts), method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with make_opener().open(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode("utf-8", "replace")}


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    if "--slug" not in args:
        print(__doc__)
        sys.exit(2)

    slug = args[args.index("--slug") + 1]
    env = load_env()
    channel = args[args.index("--channel") + 1] if "--channel" in args else env.get("TG_CHANNEL_ID", "")
    mode = args[args.index("--mode") + 1] if "--mode" in args else ("short" if "--short" in args else "full")
    dry_run = "--dry-run" in args

    article = parse_article(slug)
    print("статья:", article["title"])
    print("канал:", channel or "—")
    print("режим:", mode)

    if mode == "short":
        payload = build_short(article)
        print("\n--- подпись (%d знаков) ---\n%s" % (len(payload), payload))
    else:
        payload, truncated = build_full(article)
        print("\n--- сообщение (%d знаков%s) ---" % (len(payload), ", усечено" if truncated else ""))
        print(payload[:1200] + ("\n…" if len(payload) > 1200 else ""))

    if dry_run:
        print("\n[сухой прогон] ничего не отправлено")
        return
    if not channel:
        print("\nНет канала: --channel @name или TG_CHANNEL_ID")
        sys.exit(2)

    token = env.get("TG_BOT_TOKEN")
    if not token:
        print("\nНет TG_BOT_TOKEN")
        sys.exit(2)

    if mode == "short" and article["cover"] and article["cover"].exists():
        result = send_photo(token, channel, article["cover"], payload)
    else:
        result = send_text(token, channel, payload, preview=True)
    print("\nрезультат:", json.dumps(result, ensure_ascii=False)[:300])


if __name__ == "__main__":
    main()
