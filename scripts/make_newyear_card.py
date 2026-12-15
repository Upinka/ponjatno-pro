#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Новогодняя картинка к статье: открытка с ёлкой, снежинками и гирляндой.

    python scripts/make_newyear_card.py --slug girlyanda --title "Проверьте гирлянду до включения" \
        --note "10–15 минут на проверку — и праздник без пожара" --source "Понятно про"

Результат: static/img/<slug>-newyear.png
Вставка в статью: ![подпись](/static/img/<slug>-newyear.png)
"""
from __future__ import annotations

import argparse
import math
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "img"
W, H = 1200, 675

FONTS_B = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
FONTS_R = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]


def font(cands, size):
    for path in cands:
        if pathlib.Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def gradient(top, bottom):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    return img


def wrap(text, fnt, width, d):
    words, lines, cur = text.split(), [], ""
    for w in words:
        probe = (cur + " " + w).strip()
        if d.textlength(probe, font=fnt) <= width:
            cur = probe
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def render(slug, title, note, source):
    img = gradient((185, 28, 28), (60, 10, 10)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    rnd = random.Random(slug)
    gold = (253, 224, 71)
    # гирлянда
    for i in range(28):
        x = int(W * i / 28)
        y = int(34 + math.sin(i / 2.2) * 12)
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=gold + (230,))
    # снег
    for _ in range(70):
        cx, cy = rnd.randint(0, W), rnd.randint(40, H - 20)
        r = rnd.randint(2, 5)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 180))
    # ёлка справа
    cx = int(W * 0.84)
    base = int(H * 0.90)
    for layer in range(3):
        half = int(W * (0.085 - layer * 0.02))
        top = base - int(H * (0.18 + layer * 0.15))
        d.polygon([(cx, top), (cx - half, top + int(H * 0.24)), (cx + half, top + int(H * 0.24))],
                  fill=(22, 101, 52, 230))
    d.rectangle([cx - 12, base - 4, cx + 12, base + 26], fill=(120, 53, 15, 240))
    d.ellipse([cx - 15, base - int(H * 0.66) - 15, cx + 15, base - int(H * 0.66) + 15], fill=gold + (245,))

    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)
    f_title, f_note, f_src = font(FONTS_B, 54), font(FONTS_R, 30), font(FONTS_R, 20)
    y = 130
    for line in wrap(title, f_title, W - 360, d)[:3]:
        d.text((64, y), line, font=f_title, fill=(255, 255, 255))
        y += 66
    if note:
        for line in wrap(note, f_note, W - 190, d)[:2]:
            d.text((64, y + 12), line, font=f_note, fill=(254, 240, 138))
            y += 40
    d.text((64, H - 44), (source or "Понятно про"), font=f_src, fill=(255, 255, 255))
    d.text((W - 220, H - 44), "ponjatno-pro.ru", font=f_src, fill=(255, 255, 255))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / (slug + "-newyear.png")
    img.convert("RGB").save(out, "PNG", optimize=True)
    return out


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--note", default="")
    ap.add_argument("--source", default="")
    a = ap.parse_args()
    out = render(a.slug, a.title, a.note, a.source)
    print("готово:", out)
    print("![%s](/%s)" % (a.title, out.relative_to(ROOT).as_posix()))


if __name__ == "__main__":
    main()
