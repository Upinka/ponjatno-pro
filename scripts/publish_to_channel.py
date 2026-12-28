#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация статьи в Telegram-канал, откуда её заберёт @zen_sync_bot.

Каждый пост получает картинки:
  • короткий текст (до 1024) — фото с полным текстом в подписи;
  • длинный текст — альбом 2–3 картинки + полный текст вторым сообщением;
  • если картинок в статье нет — генерируются карточки с тезисами.

В конце любого поста: ссылка на сайт, на канал и хештеги рубрики.

    python publish_to_channel.py --slug <slug> --channel -100...
    python publish_to_channel.py --slug <slug> --dry-run
    python publish_to_channel.py --slug <slug> --mode short
"""

from __future__ import annotations

import json
import time
import random
import pathlib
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

RUBRIC_TAGS = {
    "rabota-i-dohod": "#работа #доход",
    "ii-instrumenty": "#ии #нейросети",
    "dom-i-byt": "#дом #быт",
    "karta-i-put": "#авто #дача",
    "igry": "#игры",
    "muzyka": "#музыка",
}


# --------------------------------------------------------------------------- #
#  окружение, сеть, статьи
# --------------------------------------------------------------------------- #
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
                "obj": a,
                "title": a.title,
                "rubric": a.rubric,
                "lead": a.description,
                "body": build.md_to_html(a.body_md),
                "cover": ROOT / "static" / "covers" / a.cover if a.cover else None,
                "url": "https://ponjatno-pro.ru%s" % a.url_path,
            }
    raise SystemExit("Статья не найдена: " + slug)


def plain(html: str) -> str:
    html = (html.replace("</p>", "\n\n")
                .replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n"))
    text = re.sub(r"<h2[^>]*>(.*?)</h2>", r"\n\n\1\n", html, flags=re.S)
    text = re.sub(r"<h3[^>]*>(.*?)</h3>", r"\n\n\1\n", text, flags=re.S)
    text = re.sub(r"<li>(.*?)</li>", r"— \1\n", text, flags=re.S)
    text = re.sub(r"<blockquote[^>]*>(.*?)</blockquote>", r"«\1»", text, flags=re.S)
    text = re.sub(r"<figcaption[^>]*>(.*?)</figcaption>", r"\1", text, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&")
                .replace("&laquo;", "«").replace("&raquo;", "»")
                .replace("&mdash;", "—").replace("&quot;", '"'))
    text = text.replace("**", "").replace("__", "").replace("##", "")
    # Обратные кавычки вокруг inline-кода — тоже Markdown, а не часть текста.
    # В Telegram отправляется обычный текст, поэтому оставляем только содержимое.
    text = text.replace("`", "")
    text = re.sub(r"(?m)(?:^|\s)#{1,6}\s", " ", text)
    text = text.replace("", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def footer(rubric: str = "") -> str:
    # без ссылок: в Telegram ничего не рекламируем и не даём внешних ссылок
    tags = RUBRIC_TAGS.get(rubric, "")
    tag_line = ("\n\n" + tags + " #понятнопро") if tags else ""
    return tag_line


def build_full(article: dict) -> tuple[str, bool]:
    body = plain(article["body"])
    tail = footer(article["rubric"])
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


PART_LIMIT = 3000  # знаков тела на одну часть


def compose_body_footer(article: dict) -> tuple[str, str, str]:
    """Возвращает (заголовок, тело, подвал со ссылками)."""
    head = article["title"]
    body = plain(article["body"])
    tail = footer(article["rubric"])
    return head, body, tail


ONE_POST_LIMIT = 5000  # до этого объёма статью не дробим


def series_images(article: dict, count: int) -> list[Path]:
    """Готовит картинки: обложка, картинки статьи, карточки тезисов. Всем частям хватит."""
    pool: list[Path] = []
    cover = article.get("cover")
    if cover and Path(cover).exists():
        pool.append(Path(cover))
    for src in re.findall(r'<img[^>]*src="([^"]+)"', article["body"]):
        path = ROOT / "static" / "covers" / src.rsplit("/", 1)[-1]
        if path.exists() and path not in pool:
            pool.append(path)

    index = 0
    while len(pool) < count:
        card = make_quote_card(article, index)
        if card and card not in pool:
            pool.append(card)
            index += 3
        else:
            break

    while len(pool) < count and pool:
        pool.append(pool[len(pool) % max(1, len(pool) - 1)] if len(pool) > 1 else pool[0])
    return pool[:count]


def build_series(article: dict) -> list[tuple[str, str]]:
    """Делит статью на части, каждая влезает в подпись к фото. Возвращает [(подпись, ...)].

    Если текст умещается в одну подпись — возвращает один элемент, дробить не нужно.
    """
    head = article["title"]
    body = plain(article["body"])
    tail = footer(article["rubric"])
    budget = TG_CAPTION_LIMIT - len(head) - len(tail) - 60

    paragraphs = [p for p in body.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        candidate = (current + "\n\n" + para).strip() if current else para
        if len(candidate) <= budget:
            current = candidate
        else:
            if current:
                chunks.append(current)
            while len(para) > budget:
                cut = para[:budget]
                split_at = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
                split_at = split_at + 1 if split_at > budget * 0.4 else cut.rfind(" ")
                if split_at <= 0:
                    split_at = budget
                chunks.append(para[:split_at].strip())
                para = para[split_at:].strip()
            current = para
    if current:
        chunks.append(current)

    if not chunks:
        chunks = [body]

    # статья помещается в один пост — не дробим, берём целые абзацы
    total_len = len(head) + len(body) + len(tail)
    if total_len <= ONE_POST_LIMIT:
        kept: list[str] = []
        for para in paragraphs:
            candidate = "\n\n".join(kept + [para])
            if len(head) + len(candidate) + len(tail) + 40 > TG_CAPTION_LIMIT:
                break
            kept.append(para)
        text = "\n\n".join(kept) if kept else paragraphs[0]
        if len(kept) < len(paragraphs):
            text += "\n\nПродолжение — в следующей части."
        return [(head + "\n\n" + text + tail)]

    total = len(chunks)

    captions = []
    for i, chunk in enumerate(chunks, start=1):
        mark = "часть %d из %d" % (i, total)
        captions.append("%s · %s\n\n%s%s" % (head, mark, chunk, tail))
    return captions



RICH_LIMIT = 32000


def build_rich_html(article: dict) -> str:
    """Полная статья одним rich-сообщением: заголовок, картинка, текст, ссылки."""
    body = article["body"]
    # без ссылок: якоря оставляем текстом
    body = re.sub(r'<a [^>]*>(.*?)</a>', r'\1', body, flags=re.S)
    body = body.replace("<p>", "<p>")
    cover_url = ("https://ponjatno-pro.ru/static/covers/" + Path(article["cover"]).name
                 if article.get("cover") else "")
    head = "<h1>%s</h1>" % article["title"]
    lead = ("<p><i>%s</i></p>" % article["lead"]) if article.get("lead") else ""
    image = ('<img src="%s"/>' % cover_url) if cover_url else ""
    tags = RUBRIC_TAGS.get(article["rubric"], "")
    tail = ("<p>%s</p>" % tags) if tags else ""
    html = head + image + lead + body + tail
    return html[:RICH_LIMIT]


def send_rich(token: str, channel: str, html: str) -> dict:
    data = urllib.parse.urlencode({"chat_id": channel, "html": html}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendRichMessage" % token,
                                 data=data, method="POST")
    try:
        with make_opener().open(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode("utf-8", "replace")}


def collect_images(article: dict, limit: int = 3) -> list[Path]:
    found: list[Path] = []
    cover = article.get("cover")
    if cover and Path(cover).exists():
        found.append(Path(cover))
    for src in re.findall(r'<img[^>]*src="([^"]+)"', article["body"]):
        path = ROOT / "static" / "covers" / src.rsplit("/", 1)[-1]
        if path.exists() and path not in found:
            found.append(path)
        if len(found) >= limit:
            break
    return found[:limit]


def make_quote_card(article: dict, index: int) -> Path | None:
    """Карточка с тремя тезисами — чтобы у статьи было 2–3 картинки."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    bullets = [re.sub(r"<[^>]+>", "", h).strip()
               for h in re.findall(r"<h2[^>]*>(.*?)</h2>", article["body"], re.S)]
    if len(bullets) < 3:
        return None

    w, h = 1200, 630
    img = Image.new("RGB", (w, h), (16, 24, 39))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(16 + int(20 * t), 24 + int(16 * t), 39 + int(40 * t)))

    def load(paths: list[str], size: int):
        for p in paths:
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()

    bold = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
    reg = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]

    d.text((70, 56), "ПОНЯТНО ПРО", font=load(reg, 26), fill=(148, 163, 184))
    y = 150
    for i, bullet in enumerate(bullets[index:index + 3], start=1):
        d.text((70, y), "%d. %s" % (i, bullet[:58]), font=load(bold, 40), fill=(255, 255, 255))
        y += 92
    d.text((70, h - 60), "Понятно про", font=load(reg, 22), fill=(148, 163, 184))

    out = ROOT / "dzen-manual" / "cards"
    out.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\-]+", "_", article["title"])[:40]
    path = out / ("%s-card-%d.jpg" % (safe, index + 1))
    img.save(path, "JPEG", quality=88, optimize=True)
    return path


# --------------------------------------------------------------------------- #
#  отправка
# --------------------------------------------------------------------------- #
def send_text(token: str, channel: str, text: str, preview: bool = False,
              reply_to: int | None = None) -> dict:
    params = {"chat_id": channel, "text": text,
              "disable_web_page_preview": "false" if preview else "true"}
    if reply_to:
        params["reply_to_message_id"] = reply_to
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token,
                                 data=data, method="POST")
    try:
        with make_opener().open(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode("utf-8", "replace")}


def send_photo(token: str, channel: str, image: Path, caption: str) -> dict:
    boundary = "----dshphoto"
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


def send_album(token: str, channel: str, images: list[Path], caption: str = "") -> dict:
    boundary = "----dshalbum"
    parts: list[bytes] = [
        ("--%s\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n%s\r\n"
         % (boundary, channel)).encode("utf-8")
    ]
    media = []
    for i, _ in enumerate(images):
        item = {"type": "photo", "media": "attach://file%d" % i}
        if i == 0 and caption:
            item["caption"] = caption
        media.append(item)
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"media\"\r\n\r\n%s\r\n"
                  % (boundary, json.dumps(media, ensure_ascii=False))).encode("utf-8"))
    for i, path in enumerate(images):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"file%d\"; filename=\"%s\"\r\n"
                      "Content-Type: image/jpeg\r\n\r\n" % (boundary, i, path.name)).encode("utf-8"))
        parts.append(path.read_bytes())
        parts.append(b"\r\n")
    parts.append(("--%s--\r\n" % boundary).encode("utf-8"))
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendMediaGroup" % token, data=b"".join(parts),
        method="POST", headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with make_opener().open(req, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode("utf-8", "replace")}


def preflight(article: dict, payload: str, images: list[Path]) -> list[str]:
    """Шаги 1 и 3 протокола: есть текст, есть картинки, нет ошибок в фактах."""
    problems: list[str] = []

    # 1. текст и картинки
    if len(payload.strip()) < 300:
        problems.append("текст слишком короткий (%d знаков)" % len(payload.strip()))
    if not images:
        problems.append("нет ни одной картинки")

    # 3. чистота разметки: в канал не должны уйти **, ##, 
    for junk in ("**", "##", "`"):
        if junk in payload:
            problems.append("в тексте осталась разметка: %s" % junk)

    # 4. фактчек по стандарту глубины
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import quality_check  # noqa: E402

        obj = article.get("obj")
        if obj is not None:
            score, issues = quality_check.check(obj)
            if score < 70:
                problems.append("оценка качества %d < 70" % score)
            for sev, msg in issues:
                if sev == "high":
                    problems.append("критично: " + msg)
    except Exception as exc:  # noqa: BLE001
        problems.append("фактчек недоступен: %s" % exc)

    return problems


def verify_sent(kind: str, result: dict, expected_images: int) -> list[str]:
    """Шаг 2: проверяем, что вложение действительно прикрепилось."""
    problems: list[str] = []
    if not result.get("ok"):
        return ["Telegram вернул ошибку: %s" % str(result.get("error"))[:200]]

    payload = result.get("result")
    if kind == "album":
        if not isinstance(payload, list):
            problems.append("альбом не вернул список сообщений")
        else:
            if len(payload) != expected_images:
                problems.append("в альбоме %d из %d картинок" % (len(payload), expected_images))
            for item in payload:
                if not item.get("photo"):
                    problems.append("в сообщении %s нет фото" % item.get("message_id"))
    elif kind == "photo":
        if not isinstance(payload, dict) or not payload.get("photo"):
            problems.append("фото не прикрепилось")
    elif kind == "text":
        if not isinstance(payload, dict) or not (payload.get("text") or payload.get("caption")):
            problems.append("текст не отправился")
    return problems


def fit_caption(payload: str, limit: int = TG_CAPTION_LIMIT) -> str:
    """Обрезает текст до лимита подписи по границе предложения."""
    if len(payload) <= limit:
        return payload
    cut = payload[:limit - 60]
    for sep in ("\n\n", ". ", "\n"):
        index = cut.rfind(sep)
        if index > limit * 0.5:
            return payload[:index + len(sep)].rstrip() + "\n\n…"
    return cut.rstrip() + " …"


def _split_long_text(text: str, limit: int = 3600) -> list[str]:
    """Делит полный текст статьи на сообщения Telegram (лимит 4096 знаков)."""
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    cur = ""
    for para in paras:
        cand = (cur + "\n\n" + para) if cur else para
        if len(cand) <= limit:
            cur = cand
            continue
        if cur:
            chunks.append(cur)
        while len(para) > limit:
            cut = para[:limit]
            sp = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind(" "))
            if sp <= 0:
                sp = limit
            chunks.append(para[:sp].strip())
            para = para[sp:].strip()
        cur = para
    if cur:
        chunks.append(cur)
    return chunks


def publish_checked(token: str, channel: str, article: dict) -> tuple[dict, int, list[str]]:
    """Один пост: фото (обложка) + короткая подпись (заголовок + лид).

    Полный текст частями в канал НЕ отправляем: Дзен-кросспостинг
    (@zen_sync_bot) забирает каждое сообщение канала как отдельную публикацию.
    Текстовые части превращались в посты без обложки («В ответ на пост»),
    а подпись с фото — в дубль. Один пост с обложкой на статью: у всех
    публикаций в Дзене есть обложка. Полный текст — на сайте и в Дзене.
    """
    body = plain(article["body"])
    first = body.split("\n\n")[0] if body else ""
    teaser = first if len(first) <= 300 else (first[:300].rsplit(" ", 1)[0].rstrip(",.;:") + "…")
    caption = article["title"] + ("\n\n" + teaser if teaser else "")
    cover = Path(article["cover"]) if article.get("cover") else None
    images = [cover] if cover and cover.exists() else []

    # проверяем ПОЛНЫЙ текст (он уйдёт частями), а не короткую подпись к фото
    problems = preflight(article, caption + "\n\n" + body, images)
    if problems:
        return {"ok": False, "stage": "preflight", "problems": problems}, 0, problems

    if not images:
        # без обложки — отправляем сразу текстом
        result = {"ok": False, "error": "нет обложки"}
        after: list[str] = ["нет обложки"]
    else:
        result = send_photo(token, channel, images[0], caption)
        after = verify_sent("photo", result, 1)
        time.sleep(random.uniform(2.5, 6.0))  # пауза как при ручной отправке

    if result.get("ok"):
        # ВАЖНО: только фото + подпись, без текстовых «частей».
        # Дзен-кросспостинг (@zen_sync_bot) забирает каждое сообщение канала
        # отдельной публикацией: текстовые части уходили в Дзен как посты
        # БЕЗ обложки («В ответ на пост»), а подпись с фото — как дубль.
        # Один пост с обложкой на статью — так у всех публикаций есть обложка.
        print("Telegram: фото + подпись (один пост на статью, без частей)")
    return result, 1, after


def publish_article(token: str, channel: str, article: dict) -> tuple[dict, int]:
    """Публикует статью, гарантируя картинки. Возвращает (результат, число картинок)."""
    payload, _ = build_full(article)
    images = collect_images(article, limit=3)

    if len(payload) > TG_CAPTION_LIMIT and len(images) < 2:
        for index in (0, 3):
            if len(images) >= 3:
                break
            card = make_quote_card(article, index)
            if card:
                images.append(card)

    if len(payload) <= TG_CAPTION_LIMIT and images:
        return send_photo(token, channel, images[0], payload), 1

    if len(images) >= 2:
        album = send_album(token, channel, images[:3], article["title"])
        if not album.get("ok"):
            return album, len(images)
        first = album["result"][0].get("message_id")
        return send_text(token, channel, payload, preview=False, reply_to=first), len(images)

    if images:
        photo = send_photo(token, channel, images[0], article["title"])
        if not photo.get("ok"):
            return photo, 1
        return send_text(token, channel, payload, preview=False,
                         reply_to=photo["result"].get("message_id")), 1

    return send_text(token, channel, payload, preview=True), 0


# --------------------------------------------------------------------------- #
#  запуск
# --------------------------------------------------------------------------- #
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
    mode = "short" if "--mode" in args and args[args.index("--mode") + 1] == "short" else "full"
    dry_run = "--dry-run" in args

    article = parse_article(slug)
    payload = build_short(article) if mode == "short" else build_full(article)[0]
    images = collect_images(article, limit=3)
    if len(payload) > TG_CAPTION_LIMIT and len(images) < 2:
        for index in (0, 3):
            if len(images) >= 3:
                break
            card = make_quote_card(article, index)
            if card:
                images.append(card)

    print("статья:", article["title"])
    print("канал:", channel or "—")
    print("режим:", mode)
    print("текст: %d знаков, картинок: %d" % (len(payload), len(images)))
    for p in images:
        print("  картинка:", p.name)

    if "--check" in args:
        payload_chk, _ = build_full(article)
        imgs = collect_images(article, limit=3)
        if len(payload_chk) > TG_CAPTION_LIMIT and len(imgs) < 2:
            for index in (0, 3):
                if len(imgs) >= 3:
                    break
                card = make_quote_card(article, index)
                if card:
                    imgs.append(card)
        problems = preflight(article, payload_chk, imgs)
        print("ПРОВЕРКА ПЕРЕД ОТПРАВКОЙ")
        print("  текст:", len(payload_chk), "знаков")
        print("  картинок:", len(imgs))
        if problems:
            print("  проблемы:")
            for item in problems:
                print("    -", item)
            sys.exit(1)
        print("  всё в порядке, можно отправлять")
        return

    if dry_run:
        print("\n--- начало текста ---")
        print(payload[:800] + ("\n…" if len(payload) > 800 else ""))
        print("\n[сухой прогон] ничего не отправлено")
        return

    token = env.get("TG_BOT_TOKEN")
    if not channel:
        print("Нет канала: --channel @name или TG_CHANNEL_ID")
        sys.exit(2)
    if not token:
        print("Нет TG_BOT_TOKEN")
        sys.exit(2)

    result, used, problems = publish_checked(token, channel, article)
    print("\nкартинок в посте:", used)
    if problems:
        print("ПРОБЛЕМЫ — публикация не подтверждена:")
        for item in problems:
            print("  -", item)
        sys.exit(1)
    print("проверка прикрепления: ок")
    print("результат:", json.dumps(result, ensure_ascii=False)[:200])
    # помечаем материал как отправленный, чтобы резервный канал не дублировал его
    try:
        import datetime as _dt
        fp = pathlib.Path(__file__).resolve().parent.parent / "dzen-manual" / "tg_fallback.json"
        data = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {}
        record = {"at": _dt.datetime.now().isoformat(timespec="seconds"),
                  "images": used, "source": "pipeline"}
        message_id = (result.get("result") or {}).get("message_id")
        if isinstance(message_id, int):
            record["message_id"] = message_id
        data[slug] = record
        fp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    main()
