#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Подбор тематической картинки со свободной лицензией (Wikimedia Commons).

    python scripts/fetch_image.py --slug girlyanda --query "christmas lights" --out girlyanda-1

Ищет растровые изображения в Wikimedia Commons, оставляет только свободные
лицензии (CC0, Public Domain, CC BY, CC BY-SA), скачивает файл в
static/img/<out>.jpg и сохраняет рядом <out>.json с автором и лицензией.

Важно: атрибуция обязательна для CC BY / CC BY-SA — она попадает в подпись
к картинке в статье. Трогать файлы с лицензиями NC/ND или без лицензии нельзя.
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys
import urllib.parse
import urllib.request

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "img"
API = "https://commons.wikimedia.org/w/api.php"
UA = "PonjatnoProBot/1.0 (https://ponjatno-pro.ru; editorial use)"
ALLOWED = ("cc0", "public domain", "cc by", "cc-by", "cc by-sa", "cc-by-sa", "pd")


def api(params: dict) -> dict:
    params = dict(params, format="json")
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    import time
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:  # поиск на Commons бывает перегружен
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise SystemExit("API Commons недоступен: %s" % last)


def search(query: str, limit: int = 30) -> list[dict]:
    import time
    pages = {}
    for attempt in range(4):
        d = api({
            "action": "query",
            "generator": "search",
            "gsrsearch": query + " filetype:bitmap",
            "gsrnamespace": 6,
            "gsrlimit": limit,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
            "iiurlwidth": 1600,
        })
        pages = (d.get("query") or {}).get("pages") or {}
        if pages:
            break
        time.sleep(2.0 * (attempt + 1))
    out = []
    for p in pages.values():
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        out.append({
            "title": p.get("title", ""),
            "mime": info.get("mime", ""),
            "width": info.get("width", 0),
            "height": info.get("height", 0),
            "url": info.get("thumburl") or info.get("url"),
            "page": info.get("descriptionurl", ""),
            "license": lic,
            "artist": (meta.get("Artist") or {}).get("value", ""),
            "credit": (meta.get("Credit") or {}).get("value", ""),
        })
    return out


def clean(html: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", html or "").replace("&amp;", "&").strip()[:120]


def pick(cands: list[dict]) -> dict | None:
    # сначала горизонтальные кадры — они лучше ложатся в статью
    cands = sorted(cands, key=lambda c: (c["width"] > c["height"] * 1.2, c["width"]), reverse=True)
    for c in cands:
        lic = (c["license"] or "").lower()
        if not c["url"] or not any(a in lic for a in ALLOWED):
            continue
        if "nc" in lic or "nd" in lic:
            continue
        if c["mime"] not in ("image/jpeg", "image/png"):
            continue
        if c["width"] < 800:
            continue
        return c
    return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()

    cands = search(a.query, a.limit)
    chosen = pick(cands)
    if not chosen:
        print("подходящей свободной картинки не найдено; кандидатов:", len(cands))
        for c in cands[:5]:
            print(" ", c["license"], "|", clean(c["title"]))
        raise SystemExit(1)

    req = urllib.request.Request(chosen["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((1400, 1400))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / (a.out + ".jpg")
    img.save(out, "JPEG", quality=86, optimize=True)

    meta = {
        "file": out.name,
        "title": clean(chosen["title"]),
        "license": chosen["license"],
        "artist": clean(chosen["artist"]),
        "page": chosen["page"],
        "source": "Wikimedia Commons",
    }
    (OUT_DIR / (a.out + ".json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("готово:", out)
    print("автор:", meta["artist"])
    print("лицензия:", meta["license"])
    print("страница:", meta["page"])
    print("в статью: ![%s](/static/img/%s) — с подписью и указанием автора/лицензии"
          % (meta["title"], out.name))


if __name__ == "__main__":
    main()
