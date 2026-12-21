#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генератор статического сайта-источника для Дзена («Дзен для медиа» + RSS 2.0).

Что делает:
  * читает статьи из content/<рубрика>/<slug>.md с front matter;
  * собирает HTML-сайт в public/ (ЧПУ-адреса, без UTM и параметров);
  * формирует feed.xml по требованиям Дзена: RSS 2.0, content:encoded в CDATA,
    guid, pubDate в RFC 822 (+0300), enclosure для обложки;
  * создаёт robots.txt, sitemap.xml, CNAME и копирует файлы подтверждения прав.

Только стандартная библиотека Python. Запуск:
    python build.py
    python build.py --clean
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "site.config.json"
CONTENT_DIR = ROOT / "content"
STATIC_DIR = ROOT / "static"
PUBLIC_DIR = ROOT / "public"
ADS_DIR = ROOT / "ads"

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]

MSK = timezone(timedelta(hours=3))

# Заполняются в build(): адрес сайта и префикс пути (для хостинга в подкаталоге).
BASE = ""
PREFIX = ""


def rel(path: str) -> str:
    """Внутренняя ссылка с учётом подкаталога, например username.github.io/repo."""
    return (PREFIX + path) if PREFIX else path


# --------------------------------------------------------------------------- #
#  Утилиты
# --------------------------------------------------------------------------- #
def ep(text: str) -> str:
    """Экранирование текста для HTML/XML."""
    return html.escape(text, quote=False)


def ea(text: str) -> str:
    """Экранирование для XML-атрибутов."""
    return html.escape(text, quote=True)


def rfc822(dt: datetime) -> str:
    """RFC 822 без зависимости от локали (Windows отдаёт русские имена дней)."""
    return "%s, %02d %s %04d %02d:%02d:%02d %s" % (
        WEEKDAYS[dt.weekday()], dt.day, MONTHS[dt.month - 1], dt.year,
        dt.hour, dt.minute, dt.second, dt.strftime("%z"),
    )


def human_date(dt: datetime) -> str:
    return "%d %s %d" % (dt.day, MONTHS_RU[dt.month - 1], dt.year)


def reading_time(md: str) -> int:
    """Примерное время чтения в минутах (180 слов в минуту)."""
    words = len(re.sub(r"[#>*_`\[\]()!-]", " ", md).split())
    return max(1, round(words / 180))


def iso_date(dt: datetime) -> str:
    return dt.isoformat()


# --------------------------------------------------------------------------- #
#  Разбор статей
# --------------------------------------------------------------------------- #
@dataclass
class Article:
    slug: str
    rubric: str
    title: str
    description: str
    date: datetime
    author: str
    tags: list
    cover: str
    body_md: str
    source: Path
    feed_exclude: bool = False
    kind: str = "article"   # article | note | instruction

    @property
    def url_path(self) -> str:
        return "/%s/%s/" % (self.rubric, self.slug)


def parse_front_matter(raw: str, src: Path) -> tuple[dict, str]:
    if not raw.startswith("---"):
        raise SystemExit("Нет front matter в %s (файл должен начинаться с ---)" % src)
    parts = raw.split("---", 2)
    if len(parts) < 3:
        raise SystemExit("Незакрытый front matter в %s" % src)
    meta: dict = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()
    return meta, parts[2].lstrip("\n")


def load_articles() -> list[Article]:
    articles: list[Article] = []
    skipped: list[str] = []
    for path in sorted(CONTENT_DIR.rglob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"), path)
        if meta.get("status", "published").lower() == "draft":
            skipped.append(str(path.relative_to(ROOT)))
            continue
        raw_date = meta.get("date")
        if not raw_date:
            raise SystemExit("В %s не указана date" % path)
        dt = datetime.fromisoformat(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=MSK)
        dt = dt.astimezone(MSK)
        articles.append(Article(
            slug=meta.get("slug") or path.stem,
            rubric=path.parent.name,
            title=meta.get("title", path.stem),
            description=meta.get("description", ""),
            date=dt,
            author=meta.get("author", ""),
            tags=[t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
            cover=meta.get("cover", ""),
            body_md=body,
            source=path,
            feed_exclude=meta.get("feed_exclude", "").lower() in ("true", "1", "yes"),
            kind=(meta.get("kind") or "article").strip().lower(),
        ))
    articles.sort(key=lambda a: a.date, reverse=True)
    if skipped:
        print("  черновики пропущены: %d" % len(skipped))
    return articles


# --------------------------------------------------------------------------- #
#  Markdown (подмножество, совместимое с разрешённым в Дзене HTML)
# --------------------------------------------------------------------------- #
def inline(text: str) -> str:
    out = ep(text)
    # ссылки [текст](url) — только http(s) или внутренние
    def _link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2)
        if not (url.startswith("http://") or url.startswith("https://") or url.startswith("/")):
            return label
        external = url.startswith("http")
        attrs = ' rel="nofollow noopener" target="_blank"' if external else ""
        return '<a href="%s"%s>%s</a>' % (ea(url), attrs, label)

    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _link, out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", out)
    return out




def add_toc(html_text: str) -> str:
    """Оглавление для длинных статей: держит читателя, даёт быструю навигацию."""
    counter = [0]

    def repl(match: re.Match) -> str:
        counter[0] += 1
        return '<h2 id="s%d">%s</h2>' % (counter[0], match.group(1))

    new_html = re.sub(r"<h2>(.*?)</h2>", repl, html_text, flags=re.S)
    if counter[0] < 4:
        return html_text
    items = re.findall(r'<h2 id="(s\d+)">(.*?)</h2>', new_html, flags=re.S)
    links = "".join('<li><a href="#%s">%s</a></li>' % (anchor, title)
                     for anchor, title in items)
    nav = ('<nav class="toc"><p class="toc__title">Содержание</p>'
           '<ol>%s</ol></nav>' % links)
    return nav + new_html


def tables_to_lists(html_text: str) -> str:
    """Дзен не принимает <table> — переводим таблицы в список для ленты."""
    def repl(match: re.Match) -> str:
        table = match.group(0)
        items = []
        for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
            cells = [re.sub(r"<[^>]+>", "", c).strip()
                     for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
            cells = [c for c in cells if c]
            if not cells:
                continue
            head = cells[0]
            rest = "; ".join(cells[1:])
            items.append("<li><b>%s</b>%s</li>" % (head, (" — " + rest) if rest else ""))
        return "<ul>%s</ul>" % "".join(items) if items else ""
    return re.sub(r"<table>.*?</table>", repl, html_text, flags=re.S)


def md_to_html(md: str) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    para: list[str] = []
    i = 0

    def flush_para() -> None:
        if para:
            blocks.append("<p>%s</p>" % inline(" ".join(x.strip() for x in para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            flush_para()
            i += 1
            continue

        if stripped.startswith("### "):
            flush_para()
            blocks.append("<h3>%s</h3>" % inline(stripped[4:]))
            i += 1
            continue

        if stripped.startswith("## "):
            flush_para()
            blocks.append("<h2>%s</h2>" % inline(stripped[3:]))
            i += 1
            continue

        m_img = re.match(r"^!\[(.*?)\]\(([^)\s]+)\)$", stripped)
        if m_img:
            flush_para()
            alt, src = m_img.group(1), m_img.group(2)
            cap = "<figcaption>%s</figcaption>" % inline(alt) if alt else ""
            blocks.append('<figure><img src="%s" alt="%s">%s</figure>'
                          % (ea(src), ea(alt), cap))
            i += 1
            continue

        if re.match(r"^[-*] ", stripped):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^[-*] ", lines[i].strip()):
                items.append("<li>%s</li>" % inline(lines[i].strip()[2:]))
                i += 1
            blocks.append("<ul>%s</ul>" % "".join(items))
            continue

        if re.match(r"^\d+\. ", stripped):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^\d+\. ", lines[i].strip()):
                items.append("<li>%s</li>" % inline(re.sub(r"^\d+\. ", "", lines[i].strip())))
                i += 1
            blocks.append("<ol>%s</ol>" % "".join(items))
            continue

        if stripped.startswith("|"):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not (cells and re.fullmatch(r":?-{2,}:?", cells[0] or "")):
                    rows.append(cells)
                i += 1
            if rows:
                head, body_rows = rows[0], rows[1:]
                html = ("<table><thead><tr>" +
                        "".join("<th>%s</th>" % inline(c) for c in head) +
                        "</tr></thead><tbody>")
                for r in body_rows:
                    html += "<tr>" + "".join("<td>%s</td>" % inline(c) for c in r) + "</tr>"
                html += "</tbody></table>"
                blocks.append(html)
            continue

        if stripped.startswith("> "):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote.append(lines[i].strip()[2:])
                i += 1
            blocks.append("<blockquote><p>%s</p></blockquote>" % inline(" ".join(quote)))
            continue

        para.append(stripped)
        i += 1

    flush_para()
    return "\n".join(blocks)


# --------------------------------------------------------------------------- #
#  Шаблоны
# --------------------------------------------------------------------------- #
def nav_html(rubrics: list[dict], active: str | None = None) -> str:
    items = ['<a class="nav__link%s" href="%s">Главная</a>'
             % (" nav__link--active" if active == "index" else "", rel("/"))]
    for r in rubrics:
        cls = " nav__link--active" if active == r["slug"] else ""
        items.append('<a class="nav__link%s" href="%s">%s</a>'
                     % (cls, rel("/%s/" % r["slug"]), ep(r["title"])))
    return "\n".join(items)


def head_html(cfg: dict, title: str, description: str, canonical: str,
              og_type: str = "website", cover_url: str = "") -> str:
    base = cfg["site"]["base_url"].rstrip("/")
    metrika = cfg.get("analytics", {}).get("yandex_metrika_id")
    # Код счётчика: приоритет — файл analytics/metrika.html (вставляется дословно,
    # как можно раньше в <head>). Если файла нет — генерируем минимальный сниппет.
    counter_html = ""
    snippet_file = cfg.get("analytics", {}).get("metrika_snippet_file")
    if snippet_file:
        snippet_path = ROOT / snippet_file
        if snippet_path.exists():
            counter_html = snippet_path.read_text(encoding="utf-8").strip() + "\n"
        else:
            print("  ВНИМАНИЕ: нет файла счётчика %s" % snippet_path)
    if not counter_html and metrika:
        counter_html = (
            '<script>(function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};'
            'm[i].l=1*new Date();for(var j=0;j<document.scripts.length;j++){if(document.scripts[j].src===r){return;}}'
            'k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)})'
            '(window,document,"script","https://mc.yandex.ru/metrika/tag.js","ym");'
            'ym(%s,"init",{clickmap:true,trackLinks:true,accurateTrackBounce:true});</script>'
            '<noscript><div><img src="https://mc.yandex.ru/watch/%s" style="position:absolute;left:-9999px" alt=""></div></noscript>\n'
            % (metrika, metrika)
        )
    og_image = ('<meta property="og:image" content="%s">' % ea(cover_url)) if cover_url else ""
    stylesheet = '<link rel="stylesheet" href="%s">\n' % rel("/static/style.css")
    verify_tags = ""
    for tag in cfg.get("verification", {}).get("meta_tags", []) or []:
        name, content = tag.get("name"), tag.get("content")
        if name and content:
            verify_tags += '<meta name="%s" content="%s">\n' % (ea(name), ea(content))
    # рекламные пиксели (Дзен, ВК, любые) — вставляются как есть
    for pixel in cfg.get("analytics", {}).get("pixels", []) or []:
        html_code = pixel.get("html") or ""
        if html_code:
            verify_tags += html_code.strip() + "\n"
    return (
        '<!DOCTYPE html>\n<html lang="ru">\n<head>\n'
        '<meta charset="utf-8">\n'
        '%s'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="mitgo-verification" content="d277bb23-32b0-4589-8a37-c0493b4294d7" />\n'
        "<title>%s</title>\n"
        '<meta name="description" content="%s">\n'
        '<link rel="canonical" href="%s">\n'
        '<link rel="icon" href="%s" type="image/svg+xml">\n'
        '<link rel="icon" href="%s" sizes="32x32" type="image/png">\n'
        '<link rel="apple-touch-icon" href="%s">\n'
        '<link rel="alternate" type="application/rss+xml" title="RSS" href="%s/%s">\n'
        '<meta property="og:type" content="%s">\n'
        '<meta property="og:title" content="%s">\n'
        '<meta property="og:description" content="%s">\n'
        '<meta property="og:url" content="%s">\n%s'
        '%s'
        '%s\n</head>\n'
        % (counter_html,
           ep(title), ea(description), ea(canonical),
           rel("/static/favicon.svg"), rel("/static/favicon-32.png"),
           rel("/static/apple-touch-icon.png"),
           base, cfg["feed"]["path"],
           og_type, ea(title), ea(description), ea(canonical), og_image,
           stylesheet, verify_tags)
    )


def page_html(cfg: dict, title: str, description: str, canonical: str,
              content: str, active: str | None = None, og_type: str = "website",
              cover_url: str = "", ad_top: str = "", ad_bottom: str = "",
              body_class: str = "") -> str:
    base = cfg["site"]["base_url"].rstrip("/")
    site = cfg["site"]
    links = cfg.get("links", {})
    dzen_link = (' &middot; <a href="%s" rel="noopener">Мы в Дзене</a>' % ea(links["dzen"])
                 if links.get("dzen") else "")
    tg_link = (' &middot; <a href="%s" rel="noopener">Telegram</a>' % ea(links["telegram"])
               if links.get("telegram") else "")
    return (
        head_html(cfg, title, description, canonical, og_type, cover_url)
        + ("<body class=\"%s\">\n" % ea(body_class) if body_class else "<body>\n")
        + '<header class="site-header">\n'
        '<a class="logo" href="%s">%s</a>\n'
        '<p class="tagline">%s</p>\n'
        '<nav class="nav">%s</nav>\n'
        '</header>\n<main class="wrap">\n%s\n%s\n%s\n</main>\n'
        '<footer class="site-footer">\n'
        '<p>%s &middot; <a href="%s">RSS</a>%s%s</p>\n'
        '<p class="muted">%s</p>\n'
        '<p class="muted legal">Материалы носят информационный характер и не являются '
        'юридической, медицинской или инвестиционной консультацией. '
        '<a href="/redakciya/">Редакция и контакты</a> · <a href="/disclaimer/">Дисклеймер</a> · <a href="/privacy/">Политика конфиденциальности</a></p>\n'
        '</footer>\n%s%s</body>\n</html>\n'
        % (rel("/"), ep(site["title"]), ep(site.get("tagline", "")),
           nav_html(cfg["rubrics"], active), ad_top, content, ad_bottom,
           ep(site["title"]), rel("/" + cfg["feed"]["path"].lstrip("/")),
           dzen_link, tg_link,
           ep(site.get("copyright", "")), events_script(cfg), cookie_banner())
    )


def cookie_banner() -> str:
    """Уведомление о cookie и Яндекс.Метрике (152-ФЗ)."""
    return (
        '<div id="cookie-banner" role="dialog" aria-label="Использование cookie" '
        'style="position:fixed;left:0;right:0;bottom:0;z-index:9998;background:#1f2937;color:#fff;'
        'padding:12px 16px;font-size:14px;line-height:1.4;display:flex;gap:12px;align-items:center;'
        'flex-wrap:wrap;justify-content:center;">'
        '<span>Мы используем cookie и Яндекс.Метрику, чтобы понимать, какие материалы читают. '
        'Продолжая пользоваться сайтом, вы соглашаетесь с этим. '
        '<a href="/privacy/" style="color:#fbbf24;text-decoration:underline">Политика конфиденциальности</a></span>'
        '<button type="button" onclick="localStorage.setItem(\'cookie-ok\',\'1\');'
        'document.getElementById(\'cookie-banner\').style.display=\'none\';" '
        'style="background:#fbbf24;color:#111827;border:0;border-radius:6px;padding:6px 14px;'
        'font-weight:600;cursor:pointer">Понятно</button></div>'
        '<script>try{if(localStorage.getItem(\'cookie-ok\')===\'1\')'
        'document.getElementById(\'cookie-banner\').style.display=\'none\';}catch(e){}</script>'
    )


def events_script(cfg: dict) -> str:
    """События для Метрики/пикселей: открытие статьи, полное чтение, внешний переход."""
    metrika = cfg.get("analytics", {}).get("yandex_metrika_id")
    if not metrika:
        return ""
    return (
        "<script>\n"
        "(function(){\n"
        "  var ID=%s;\n"
        "  function goal(n){ try{ if(window.ym){ ym(ID,'reachGoal',n); } }catch(e){} }\n"
        "  if (document.querySelector('.post')) { goal('article_open'); }\n"
        "  var sent=false;\n"
        "  function fullRead(){\n"
        "    if (sent) return; sent=true; goal('article_full_read');\n"
        "  }\n"
        "  window.addEventListener('scroll', function(){\n"
        "    var d=document.documentElement;\n"
        "    if (!d.scrollHeight) return;\n"
        "    if ((d.scrollTop+window.innerHeight)/d.scrollHeight > 0.9) fullRead();\n"
        "  }, {passive:true});\n"
        "  document.addEventListener('click', function(e){\n"
        "    var a=e.target && e.target.closest ? e.target.closest('a') : null;\n"
        "    if (!a || !a.hostname) return;\n"
        "    if (a.hostname !== location.hostname) goal('external_click');\n"
        "  }, true);\n"
        "})();\n"
        "</script>\n"
        % json.dumps(metrika)
    )


def rubric_title(cfg: dict, slug: str) -> str:
    for r in cfg["rubrics"]:
        if r["slug"] == slug:
            return r["title"]
    return ""


def article_card(a: Article, cfg: dict) -> str:
    cover = ""
    if a.cover:
        cover = '<img class="card__img" src="%s" alt="%s" loading="lazy">' % (
            ea(cover_url(cfg, a.cover)), ea(a.title))
    chip = "" if a.cover else ('<p class="card__rubric">%s</p>\n' % ep(rubric_title(cfg, a.rubric)))
    kind_badge = ""
    if a.kind in ("note", "instruction"):
        label = "Заметка" if a.kind == "note" else "Инструкция"
        kind_badge = '<p class="card__kind">%s</p>\n' % label
    return (
        '<article class="card card--%s">\n'
        '<a class="card__link" href="%s">\n%s'
        '<div class="card__body">\n'
        '%s%s'
        '<h2 class="card__title">%s</h2>\n'
        '<p class="card__desc">%s</p>\n'
        '<p class="card__meta">%s &middot; %d мин чтения</p>\n'
        '</div>\n'
        '</a>\n</article>\n'
        % (ea(a.kind), rel(a.url_path), cover, kind_badge, chip, ep(a.title),
           ep(a.description), human_date(a.date), reading_time(a.body_md))
    )


def cover_url(cfg: dict, filename: str) -> str:
    if filename.startswith("http"):
        return filename
    return "%s/static/covers/%s" % (cfg["site"]["base_url"].rstrip("/"), filename)


# --------------------------------------------------------------------------- #
#  Сборка
# --------------------------------------------------------------------------- #
def build(clean: bool = False) -> None:
    if not CONFIG_PATH.exists():
        raise SystemExit("Нет site.config.json рядом с build.py")
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    base = cfg["site"]["base_url"].rstrip("/")
    global BASE, PREFIX
    BASE = base
    PREFIX = urlparse(base).path.rstrip("/")

    if clean and PUBLIC_DIR.exists():
        shutil.rmtree(PUBLIC_DIR)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    articles = load_articles()
    if not articles:
        raise SystemExit("Статьи не найдены в content/")

    rubrics = {r["slug"]: r for r in cfg["rubrics"]}
    unknown = {a.rubric for a in articles} - set(rubrics)
    if unknown:
        raise SystemExit("Рубрики без описания в site.config.json: %s" % ", ".join(sorted(unknown)))

    # рекламный код РСЯ (вставляется как есть)
    ad_html = ""
    ads = cfg.get("ads", {})
    if ads.get("enabled"):
        snippet_path = ADS_DIR / ads.get("rsy_snippet", "rsy.html")
        if snippet_path.exists():
            ad_html = snippet_path.read_text(encoding="utf-8")
        else:
            print("  ВНИМАНИЕ: ads.enabled=true, но %s не найден" % snippet_path)
    ad_top = '<div class="ad-slot">%s</div>' % ad_html if ad_html else ""
    ad_bottom = ad_top

    # --- статьи -----------------------------------------------------------
    for a in articles:
        body_html = add_toc(md_to_html(a.body_md))
        if a.kind != "note":
            links_cfg = cfg.get("links") or {}
            dzen_link = links_cfg.get("dzen") or links_cfg.get("telegram") or ""
            href = (' <a href="%s" rel="noopener">Перейти в канал</a>' % ea(dzen_link)) if dzen_link else ""
            mid = ('<aside class="cta cta--mid"><p class="cta__title">Обсудим?</p>'
                   '<p class="cta__text">Напишите в комментариях, как обстоят дела у вас: '
                   'мы читаем и отвечаем, а самые частые случаи разбираем отдельно.<span class="cta__links">'
                   + href + '</span></p></aside>')
            h2s = [m.start() for m in __import__("re").finditer("</h2>", body_html)]
            if len(h2s) >= 2:
                pos = h2s[1] + 5
                body_html = body_html[:pos] + mid + body_html[pos:]
        cover_block = ""
        cover_abs = ""
        if a.cover:
            cover_abs = cover_url(cfg, a.cover)
            cover_block = '<img class="hero" src="%s" alt="%s">' % (ea(cover_abs), ea(a.title))
        jsonld = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": a.title,
            "description": a.description,
            "datePublished": iso_date(a.date),
            "author": {"@type": "Person", "name": a.author or cfg["site"]["author"]},
            "image": cover_abs or None,
            "publisher": {"@type": "Organization", "name": cfg["site"]["title"]},
            "mainEntityOfPage": base + a.url_path,
        }
        if jsonld["image"] is None:
            jsonld.pop("image")
        pool = [x for x in articles if x.slug != a.slug]
        same = sorted((x for x in pool if x.rubric == a.rubric),
                      key=lambda x: abs((x.date - a.date).total_seconds()))
        others = sorted((x for x in pool if x.rubric != a.rubric),
                        key=lambda x: abs((x.date - a.date).total_seconds()))
        related = (same[:2] + others[:1]) if same else others[:3]
        related_html = ""
        if related:
            related_html = ('<aside class="related"><h2>Читайте также</h2><ul>%s</ul></aside>'
                            % "".join('<li><a href="%s">%s</a></li>' % (rel(x.url_path), ep(x.title))
                                      for x in related))
        links = cfg.get("links", {})
        cta_links = []
        if links.get("telegram"):
            cta_links.append('<a href="%s" rel="noopener">Telegram</a>' % ea(links["telegram"]))
        if links.get("dzen"):
            cta_links.append('<a href="%s" rel="noopener">Дзен</a>' % ea(links["dzen"]))
        cta_html = ""
        if cta_links:
            cta_html = (
                '<aside class="cta"><p class="cta__title">Разборы выходят каждый день</p>'
                '<p class="cta__text">Подпишитесь на канал в Дзене, поставьте лайк и напишите в комментариях, '
                'как у вас, — на самые интересные истории отвечаем разбором.</p>'
                '<p class="cta__links">%s</p></aside>' % " · ".join(cta_links)
            )
        NY_PAGE = bool(__import__("re").search(
            r"новогод|новый год|новому году|новом году|ёлк|елк|подарк|празднич|каникул",
            (a.title + " " + (a.description or "") + " " + a.slug).lower()))
        content = (
            '<article class="post">\n'
            '<h1 class="post__title">%s</h1>\n'
            '<p class="post__meta">%s &middot; %s &middot; %s &middot; %d мин чтения</p>\n'
            "%s\n%s\n%s%s"
            '<p class="post__back"><a href="%s">&larr; Все статьи рубрики</a></p>\n'
            '</article>\n'
            '<script type="application/ld+json">%s</script>\n'
            % (ep(a.title), human_date(a.date), ep(rubrics[a.rubric]["title"]),
               ep(a.author or cfg["site"]["author"]), reading_time(a.body_md),
               cover_block, body_html, related_html, cta_html, rel("/%s/" % a.rubric),
               json.dumps(jsonld, ensure_ascii=False))
        )
        out = PUBLIC_DIR / a.rubric / a.slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            page_html(cfg, "%s — %s" % (a.title, cfg["site"]["title"]), a.description,
                      base + a.url_path, content, active=a.rubric, og_type="article",
                      cover_url=cover_abs, ad_top=ad_top,
                      body_class="ny" if NY_PAGE else "", ad_bottom=ad_bottom),
            encoding="utf-8",
        )

    # --- главная: свежее сверху + блоки по рубрикам без перекоса -----------
    _limit = 6
    _cap = 2
    _picked: list = []
    _cnt: dict = {}
    for _a in articles:                 # articles отсортированы от новых к старым
        if len(_picked) >= _limit:
            break
        if _cnt.get(_a.rubric, 0) >= _cap:
            continue
        _picked.append(_a)
        _cnt[_a.rubric] = _cnt.get(_a.rubric, 0) + 1
    cards = "".join(article_card(a, cfg) for a in _picked)

    _by_rub: dict = {}
    for _a in articles:
        _by_rub.setdefault(_a.rubric, []).append(_a)
    _blocks = []
    for _slug in sorted(_by_rub, key=lambda s: _by_rub[s][0].date, reverse=True):
        _items = _by_rub[_slug][:3]
        _cards = "".join(article_card(a, cfg) for a in _items)
        _blocks.append(
            '<section class="home-block"><h2 class="home-block__title">'
            '<a href="%s">%s</a></h2><div class="cards">%s</div></section>'
            % (rel("/%s/" % _slug), ep(rubrics[_slug]["title"]), _cards))

    index_content = (
        '<h1 class="page-title">%s</h1>\n<p class="page-lead">%s</p>\n'
        '<div class="cards">%s</div>\n%s'
        % (ep(cfg["site"]["title"]), ep(cfg["site"].get("description", "")),
           cards, "\n".join(_blocks))
    )
    (PUBLIC_DIR / "index.html").write_text(
        page_html(cfg, "%s — %s" % (cfg["site"]["title"], cfg["site"].get("tagline", "")),
                  cfg["site"].get("description", ""), base + "/",
                  index_content, active="index", ad_top=ad_top),
        encoding="utf-8",
    )

    # --- правовые страницы ------------------------------------------------
    _privacy = (
        '<p>Сайт «Понятно про» (ponjatno-pro.ru) — информационный проект о ЖКХ, деньгах, '
        'ремонте и быте. Эта политика описывает, какие данные образуются при использовании сайта.</p>'
        '<h2>Какие данные мы получаем</h2>'
        '<p>На сайте нет регистрации, форм подписки и полей ввода — персональные данные через него '
        'мы не собираем. Для оценки посещаемости используется <b>Яндекс.Метрика</b> (ООО «ЯНДЕКС»): '
        'обезличенные cookie, IP-адрес, тип браузера и устройства, просмотренные страницы. '
        'Эти данные обрабатываются только для статистики.</p>'
        '<h2>Cookie</h2>'
        '<p>Cookie можно отключить в настройках браузера — часть статистики при этом работать не будет. '
        'Продолжая пользоваться сайтом, вы соглашаетесь на использование cookie и Яндекс.Метрики.</p>'
        '<h2>Обращения</h2>'
        '<p>Если вы пишете нам через Telegram, мы получаем ваш ник, имя и текст сообщения и используем '
        'их только для ответа. Персональные данные не продаются и не передаются третьим лицам, '
        'кроме случаев, предусмотренных законодательством РФ.</p>'
        '<h2>Ваши права</h2>'
        '<p>Вы вправе запросить сведения об обработке ваших данных, их уточнение или удаление — '
        'напишите в Telegram-канал проекта: <a href="%s" rel="noopener">@ponjatnopro</a>. '
        'Мы ответим в разумный срок.</p>'
        '<p>Дата последнего обновления: 19 декабря 2026 года.</p>'
    ) % ep(cfg.get("links", {}).get("telegram", "https://t.me/ponjatnopro"))
    _disclaimer = (
        '<p>Материалы «Понятно про» носят <b>информационный характер</b> и не являются индивидуальной '
        'юридической, медицинской, инвестиционной или налоговой рекомендацией.</p>'
        '<h2>Что важно помнить</h2>'
        '<ul>'
        '<li>Тарифы, пособия, налоги, правила и цены меняются. Проверяйте актуальные значения '
        'в первоисточниках — ссылки есть в каждой статье.</li>'
        '<li>Решение о кредите, займе, ремонте, лечении или сделке принимайте с учётом своей ситуации; '
        'при необходимости обратитесь к профильному специалисту.</li>'
        '<li>Статьи о здоровье не заменяют консультацию врача: не занимайтесь самолечением.</li>'
        '<li>В статьях возможны партнёрские материалы: они помечены «Реклама», указаны рекламодатель и erid. '
        'В Telegram-канале рекламы нет. Упоминания брендов без пометки — информационные.</li>'
        '<li>Цифры в статьях — на дату публикации. Мы исправляем ошибки, если о них сообщили.</li>'
        '</ul>'
        '<h2>Перепечатка</h2>'
        '<p>Использовать материалы можно с указанием источника и ссылкой на страницу статьи. '
        'Фотографии с Wikimedia Commons используются по лицензиям с указанием автора в подписи.</p>'
        '<h2>Обратная связь</h2>'
        '<p>Нашли неточность или нарушение — напишите в Telegram-канал проекта: '
        '<a href="%s" rel="noopener">@ponjatnopro</a>.</p>'
        '<p>Дата последнего обновления: 19 декабря 2026 года.</p>'
    ) % ep(cfg.get("links", {}).get("telegram", "https://t.me/ponjatnopro"))
    _redakciya = (
        '<p>«Понятно про» — информационный проект о ЖКХ, деньгах, ремонте, быте, играх и технологиях. '
        'Мы разбираем законы, тарифы и правила со ссылками на первоисточники.</p>'
        '<h2>Выходные данные</h2>'
        '<ul>'
        '<li>Издание: «Понятно про»</li>'
        '<li>Сайт: <a href="https://ponjatno-pro.ru/">ponjatno-pro.ru</a></li>'
        '<li>Канал в Дзене: dzen.ru/ponjatno-pro.ru</li>'
        '<li>Телеграм-канал: <a href="%s" rel="noopener">@ponjatnopro</a></li>'
        '</ul>'
        '<h2>Контакты редакции</h2>'
        '<p>Связь с редакцией — через Телеграм-канал <a href="%s" rel="noopener">@ponjatnopro</a> '
        '(сообщения читаются). Электронная почта и сведения об учредителе — по запросу через Telegram.</p>'
        '<h2>Как мы работаем</h2>'
        '<p>Материалы готовит редакция «Понятно про». В каждой статье — ссылки на источники с датами. '
        'Нашли неточность — напишите в Telegram, мы исправим и укажем дату правки.</p>'
        '<p>Дата последнего обновления: 21 декабря 2026 года.</p>'
    ) % (ep(cfg.get("links", {}).get("telegram", "https://t.me/ponjatnopro")),
          ep(cfg.get("links", {}).get("telegram", "https://t.me/ponjatnopro")))
    for _p_slug, _p_title, _p_body in (
            ("privacy", "Политика конфиденциальности", _privacy),
            ("disclaimer", "Дисклеймер", _disclaimer),
            ("redakciya", "Редакция и контакты", _redakciya)):
        _p_html = ('<article class="post"><h1 class="post__title">%s</h1>\n%s</article>'
                   % (ep(_p_title), _p_body))
        _p_dir = PUBLIC_DIR / _p_slug
        _p_dir.mkdir(parents=True, exist_ok=True)
        (_p_dir / "index.html").write_text(
            page_html(cfg, "%s — %s" % (_p_title, cfg["site"]["title"]),
                      _p_title, "%s/%s/" % (base, _p_slug), _p_html,
                      active=None, ad_top=ad_top, ad_bottom=ad_bottom),
            encoding="utf-8")

    # --- рубрики ----------------------------------------------------------
    NY_SLUGS = {
        "prazdnik-bez-stressa", "kak-sostavit-novogodnee-menu", "novogodnie-slasti-na-stol",
        "zakupka-k-novomu-godu-2027", "pirog-k-novomu-godu-recept", "kak-vybrat-rybu-k-novomu-godu",
        "novogodnie-igry-2026", "podarki-kollegam-bjudzhet", "podarki-bez-pereplaty",
        "novogodnij-bjudzhet-instrukciya", "novogodnie-girlyandy-bez-pozhara",
        "girlyanda-proverka-2027-zametka", "novogodnie-plejlisty-kak-sobrat",
    }
    for slug, r in rubrics.items():
        items = [a for a in articles if a.rubric == slug]
        if slug == "novyj-god":
            # раздел «Новый год» собирает тематические статьи из всех рубрик
            ny = [a for a in articles
                  if a.slug in NY_SLUGS
                  or __import__("re").search(r"новогод|новый год|ёлк|подарк|празднич|каникул",
                                             (a.title + " " + (a.description or "")).lower())]
            items = sorted({a.slug: a for a in ny}.values(), key=lambda z: z.date, reverse=True)
        content = ('<h1 class="page-title">%s</h1>\n<p class="page-lead">%s</p>\n<div class="cards">%s</div>'
                   % (ep(r["title"]), ep(r.get("description", "")),
                      "".join(article_card(a, cfg) for a in items) or "<p>Пока пусто.</p>"))
        out = PUBLIC_DIR / slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            page_html(cfg, "%s — %s" % (r["title"], cfg["site"]["title"]),
                      r.get("description", ""), "%s/%s/" % (base, slug),
                      content, active=slug, ad_top=ad_top,
                      body_class="ny" if slug == "novyj-god" else ""),
            encoding="utf-8",
        )

    # --- редиректы со старых адресов (перенос статей в новую рубрику) ------
    redir = load_json_file(ROOT / "redirects.json") if "load_json_file" in globals() else None
    if redir is None:
        try:
            import json as _json
            redir = _json.loads((ROOT / "redirects.json").read_text(encoding="utf-8"))
        except Exception:
            redir = {}
    for r_slug, old_rubric in (redir or {}).items():
        old_dir = PUBLIC_DIR / old_rubric / r_slug
        old_dir.mkdir(parents=True, exist_ok=True)
        new_url = "/novyj-god/%s/" % r_slug
        html = ('<!doctype html><html lang="ru"><head><meta charset="utf-8">'
                '<meta http-equiv="refresh" content="0; url=%s">'
                '<link rel="canonical" href="%s%s">'
                '<title>Переход…</title></head><body>'
                '<p>Статья переехала: <a href="%s">%s</a></p></body></html>'
                % (new_url, base, new_url, new_url, new_url))
        (old_dir / "index.html").write_text(html, encoding="utf-8")

    # --- RSS --------------------------------------------------------------
    feed_cfg = cfg["feed"]
    window_days = int(feed_cfg.get("window_days", 3))
    min_items = int(feed_cfg.get("min_items", 10))
    since = datetime.now(MSK) - timedelta(days=window_days)
    available = [a for a in articles if not a.feed_exclude]
    in_window = [a for a in available if a.date >= since][
        : int(feed_cfg.get("max_items", 50))]
    # Дзен требует минимум 10 при первой подаче: если в окне мало — добираем свежими
    if len(in_window) < min_items:
        in_window = available[:max(min_items, len(in_window))]

    items_xml = []
    for a in in_window:
        abs_link = base + a.url_path
        body_html = tables_to_lists(md_to_html(a.body_md)).replace("]]>", "]]&gt;")
        enclosure = ""
        if a.cover:
            size = 0
            cover_file = STATIC_DIR / "covers" / a.cover
            if cover_file.exists():
                size = cover_file.stat().st_size
            ext = a.cover.rsplit(".", 1)[-1].lower()
            mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                    "png": "image/png", "gif": "image/gif"}.get(ext, "image/jpeg")
            enclosure = '\n    <enclosure url="%s" length="%d" type="%s"/>' % (
                ea(cover_url(cfg, a.cover)), size, mime)
        items_xml.append(
            "  <item>\n"
            "    <title>%s</title>\n"
            "    <link>%s</link>\n"
            "    <guid isPermaLink=\"true\">%s</guid>\n"
            "    <pubDate>%s</pubDate>\n"
            "    <author>%s</author>\n"
            "    <category>%s</category>\n"
            "    <category>%s</category>%s\n"
            "    <description>%s</description>\n"
            "    <content:encoded><![CDATA[%s]]></content:encoded>\n"
            "  </item>"
            % (ep(a.title), ea(abs_link), ea(abs_link), rfc822(a.date),
               ep(a.author or cfg["site"]["author"]), ea(feed_cfg.get("category", "native-draft")),
               ea(rubrics[a.rubric]["title"]), enclosure, ep(a.description), body_html)
        )

    feed_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"\n'
        '     xmlns:content="http://purl.org/rss/1.0/modules/content/"\n'
        '     xmlns:dc="http://purl.org/dc/elements/1.1/"\n'
        '     xmlns:media="http://search.yahoo.com/mrss/"\n'
        '     xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "<channel>\n"
        "  <title>%s</title>\n"
        "  <link>%s/</link>\n"
        "  <description>%s</description>\n"
        "  <language>%s</language>\n"
        "  <atom:link href=\"%s/%s\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        "  <lastBuildDate>%s</lastBuildDate>\n"
        "%s\n"
        "</channel>\n</rss>\n"
        % (ep(cfg["site"]["title"]), ea(base), ep(cfg["site"].get("description", "")),
           cfg["site"].get("language", "ru"), ea(base), feed_cfg["path"],
           rfc822(datetime.now(MSK)), "\n".join(items_xml))
    )
    feed_out = PUBLIC_DIR / feed_cfg["path"]
    feed_out.parent.mkdir(parents=True, exist_ok=True)
    feed_out.write_text(feed_xml, encoding="utf-8")

    # --- sitemap / robots / CNAME / подтверждения -------------------------
    urls = [base + "/"] + ["%s/%s/" % (base, s) for s in rubrics] + \
           [base + a.url_path for a in articles]
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n'
               % "\n".join("  <url><loc>%s</loc></url>" % ea(u) for u in urls))
    (PUBLIC_DIR / "sitemap.xml").write_text(sitemap, encoding="utf-8")

    robots = ("User-agent: *\nAllow: /\nAllow: %s\nDisallow: /*?*\nSitemap: %s/sitemap.xml\n"
              % (rel("/" + feed_cfg["path"].lstrip("/")), base))
    (PUBLIC_DIR / "robots.txt").write_text(robots, encoding="utf-8")

    host = urlparse(base).netloc
    subpath_hosting = host.startswith("localhost") or any(
        host.endswith(s) for s in (".github.io", ".pages.dev", ".netlify.app"))
    if host and "example" not in host and not subpath_hosting:
        (PUBLIC_DIR / "CNAME").write_text(host + "\n", encoding="utf-8")

    # статика (включая файлы подтверждения прав из static/root/)
    if STATIC_DIR.exists():
        shutil.copytree(STATIC_DIR, PUBLIC_DIR / "static", dirs_exist_ok=True)
        root_extra = STATIC_DIR / "root"
        if root_extra.exists():
            for f in root_extra.iterdir():
                if f.is_file():
                    shutil.copy2(f, PUBLIC_DIR / f.name)
            # static/root/ — постоянные файлы корня сайта (например, ключ IndexNow
            # и файлы подтверждения прав), поэтому после копирования не удаляем.

    print("Готово: %d статей, %d в ленте" % (len(articles), len(in_window)))
    print("Сайт:   %s" % (PUBLIC_DIR / "index.html"))
    print("RSS:    %s" % feed_out)
    if len(in_window) < 10:
        print("  ВНИМАНИЕ: в ленте меньше 10 материалов — Дзен требует минимум 10 "
              "при первой подаче. Увеличьте feed.window_days.")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    build(clean="--clean" in sys.argv)


if __name__ == "__main__":
    main()
