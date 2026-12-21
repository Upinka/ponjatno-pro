#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IndexNow-пинг: сообщает Яндексу и Bing (api.indexnow.org) о новых/обновлённых URL.

Ключ лежит в static/root/<KEY>.txt; build.py кладёт его в корень сайта
(https://ponjatno-pro.ru/<KEY>.txt), поэтому IndexNow его находит.

Использование:
    python scripts/indexnow.py --slug kak-otkryt-samozanyatost-2027
    python scripts/indexnow.py --url https://ponjatno-pro.ru/...
    python scripts/indexnow.py --all            # все URL из public/sitemap.xml
    python scripts/indexnow.py --slug ... --wait-live 120   # подождать деплой
    python scripts/indexnow.py --all --dry-run  # только показать список

Коды ответа: 200 — принято, 202 — принято (ожидает проверки ключа).
Скрипт не падает, если поисковик недоступен: печатает статус и возвращает 1,
когда ни один сервис не принял пинг (в pipeline это необязательный шаг).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST = "ponjatno-pro.ru"
BASE = "https://" + HOST
KEY = "7c4e9a2d5b1f4e86a3d6c9b0f2e7a518"
KEY_LOCATION = BASE + "/" + KEY + ".txt"
ENDPOINTS = ["https://yandex.com/indexnow", "https://api.indexnow.org/indexnow"]
UA = "Mozilla/5.0 (compatible; PonjatnoPro-IndexNow/1.0)"


def slug_to_url(slug: str) -> str | None:
    """content/<rubric>/<slug>.md -> https://ponjatno-pro.ru/<rubric>/<slug>/"""
    for p in (ROOT / "content").glob("*/*.md"):
        if p.stem == slug:
            return "%s/%s/%s/" % (BASE, p.parent.name, slug)
    return None


def sitemap_urls() -> list[str]:
    path = ROOT / "public" / "sitemap.xml"
    if not path.exists():
        path = ROOT / "sitemap.xml"
    if path.exists():
        xml = path.read_bytes()
    else:
        req = urllib.request.Request(BASE + "/sitemap.xml", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            xml = r.read()
    root = ET.fromstring(xml)
    urls = []
    for el in root.iter():
        if el.tag.endswith("loc") and (el.text or "").strip():
            urls.append(el.text.strip())
    return urls


def wait_live(url: str, timeout: int) -> bool:
    """Ждём, пока GitHub Pages отдаст новую страницу (200), иначе False."""
    deadline = time.time() + max(0, timeout)
    while True:
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        if time.time() >= deadline:
            return False
        time.sleep(5)


def send(endpoint: str, urls: list[str]) -> tuple[int | None, str]:
    payload = {
        "host": HOST,
        "key": KEY,
        "keyLocation": KEY_LOCATION,
        "urlList": urls,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, method="POST", headers={
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": UA,
    })
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read().decode("utf-8", "replace")[:200]
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            body = ""
        return e.code, body
    except Exception as e:  # noqa: BLE001 - сеть бывает любой
        return None, str(e)[:200]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="IndexNow-пинг для ponjatno-pro.ru")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--slug", help="slug статьи (content/<rubric>/<slug>.md)")
    g.add_argument("--url", help="полный URL страницы")
    g.add_argument("--all", action="store_true", help="все URL из public/sitemap.xml")
    ap.add_argument("--wait-live", type=int, default=0,
                    help="сколько секунд ждать, пока URL отдаст 200 (после деплоя)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.all:
        urls = sitemap_urls()
    elif a.url:
        urls = [a.url if a.url.startswith("http") else BASE.rstrip("/") + "/" + a.url.lstrip("/")]
    else:
        url = slug_to_url(a.slug)
        if not url:
            print("IndexNow: статья не найдена в content/ —", a.slug)
            return 2
        urls = [url]

    if not urls:
        print("IndexNow: нет URL для отправки")
        return 2

    print("IndexNow: URL %d — %s" % (len(urls), urls[0] + (" …" if len(urls) > 1 else "")))
    if a.wait_live and not a.dry_run:
        if wait_live(urls[0], a.wait_live):
            print("IndexNow: страница live (200)")
        else:
            print("IndexNow: страница не отдала 200 за %d с — всё равно пробуем пинг" % a.wait_live)
    if a.dry_run:
        print("IndexNow: dry-run, не отправляю")
        return 0

    ok = 0
    for endpoint in ENDPOINTS:
        code, body = send(endpoint, urls)
        good = code in (200, 202)
        ok += 1 if good else 0
        print("IndexNow: %s -> %s %s" % (endpoint, code, body.replace("\n", " ")[:120]))
    print("IndexNow: принято %d из %d" % (ok, len(ENDPOINTS)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
