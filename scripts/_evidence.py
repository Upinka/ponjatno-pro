#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Монтаж доказательства: скриншот черновика + его обложка с CDN."""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import dzen_publish_api as m  # noqa: E402

SHOTS = ROOT / "shots"
FONT = "C:/Windows/Fonts/arial.ttf"
FONT_B = "C:/Windows/Fonts/arialbd.ttf"

ITEMS = [
    ("6b0ac3ddda40f44389b3f06d", "igry-zimy-2026-relizy-instrukciya.jpg", "Игры зимы 2026–2027"),
    ("6b095eee2680b012bd2d1027", "gde-nejroset-vret-v-medicine.jpg", "Нейросеть и здоровье"),
    ("6b095eeec77e7d324ba47a69", "rashod-topliva-prichiny.jpg", "Расход топлива вырос"),
]


def cdn_url(img: dict) -> str:
    ns = img.get("namespace") or "zen_doc"
    group = img.get("groupId") or 271828
    name = img.get("imageName") or img.get("id")
    sizes = img.get("sizes") or {}
    size = ("lazy_smart_crop_1280x720" if "lazy_smart_crop_1280x720" in sizes
            else ("scale_1200" if "scale_1200" in sizes else "scale_2400"))
    return "https://avatars.dzeninfra.ru/get-%s/%s/%s/%s" % (ns, group, name, size)


def main() -> None:
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    for pubid, cover_file, short in ITEMS:
        pub, _, kind = m.get_publication(t, pubid)
        img = (((pub or {}).get("content") or {}).get("preview") or {}).get("image") or {}
        if not img.get("id"):
            print("НЕТ ОБЛОЖКИ", pubid)
            continue
        url = cdn_url(img)
        data = urllib.request.urlopen(url, timeout=30).read()
        cover = Image.open(io.BytesIO(data)).convert("RGB")
        cover_path = SHOTS / ("cdn-cover-%s.jpg" % pubid[-8:])
        cover.save(cover_path, quality=92)

        shot_path = SHOTS / ("draft-%s.png" % pubid[-8:])
        shot = Image.open(shot_path).convert("RGB")
        # левая колонка: верх страницы редактора (шапка + заголовок + начало текста)
        crop_h = min(shot.height, 1150)
        left = shot.crop((0, 0, shot.width, crop_h))
        left_w = 760
        left_h = int(left.height * left_w / left.width)
        left = left.resize((left_w, left_h), Image.LANCZOS)

        right_w = 460
        cover_h = int(cover.height * right_w / cover.width)
        cover_r = cover.resize((right_w, cover_h), Image.LANCZOS)

        pad = 24
        canvas_w = pad * 3 + left_w + right_w
        canvas_h = max(left_h, cover_h + 300) + pad * 2 + 30
        canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
        canvas.paste(left, (pad, pad + 30))
        x = pad * 2 + left_w
        canvas.paste(cover_r, (x, pad + 30))

        d = ImageDraw.Draw(canvas)
        f_title = ImageFont.truetype(FONT_B, 26)
        f = ImageFont.truetype(FONT, 20)
        f_small = ImageFont.truetype(FONT, 17)
        d.text((pad, pad - 2), "Черновик Дзена + обложка из preview.image", font=f_title, fill="black")
        y = pad + 30 + cover_h + 16
        d.text((x, y), short, font=f_title, fill="black")
        y += 40
        for line in [
            "pubid: " + pubid,
            "файл: " + cover_file,
            "cover id: " + str(img.get("id")),
            "CDN: %dx%d" % (cover.width, cover.height),
            "CDN отдаёт 200 и картинку: да",
        ]:
            d.text((x, y), line, font=f_small, fill=(60, 60, 60))
            y += 26
        out = SHOTS / ("evidence-%s.png" % pubid[-8:])
        canvas.save(out)
        print(out.name, canvas.size, "| cover", cover.size)


if __name__ == "__main__":
    main()
