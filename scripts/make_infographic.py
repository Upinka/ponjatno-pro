#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инфографика к статье: горизонтальная столбчатая диаграмма по числам статьи.

    python scripts/make_infographic.py --slug igrovye-podpiski-2027 \
        --title "PS Plus: цена месяца, $" \
        --data "Essential=10.99;Extra=16.99;Premium=19.99" \
        --unit "$" --source "rutab.net, 21.05.2026"

Результат: static/img/<slug>.png и строка для вставки в статью:
    ![PS Plus: цена месяца, $](/static/img/<slug>.png)

Картинка своя, без правовых рисков: рисуется локально, авторские фото не используются.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "img"

W, H = 1200, 675
BG = (247, 249, 252)
INK = (17, 24, 39)
MUTED = (107, 114, 128)
BAR = (37, 99, 235)
BAR2 = (96, 165, 250)

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
]


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if pathlib.Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap(text: str, fnt: ImageFont.FreeTypeFont, width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        probe = (cur + " " + w).strip()
        if draw.textlength(probe, font=fnt) <= width:
            cur = probe
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def parse_data(raw: str) -> list[tuple[str, float]]:
    out = []
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise SystemExit("формат данных: подпись=число;подпись=число")
        label, value = part.rsplit("=", 1)
        out.append((label.strip(), float(value.replace(",", ".").replace(" ", ""))))
    if not out:
        raise SystemExit("нет данных")
    return out


def render(slug: str, title: str, data: list[tuple[str, float]], unit: str, source: str, theme: str = "light") -> pathlib.Path:
    bg, bar1, bar2 = ((255, 248, 240), (185, 28, 28), (220, 38, 38)) if theme == "newyear" else (BG, BAR, BAR2)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    # верхняя плашка
    d.rectangle([0, 0, W, 12], fill=bar1)

    f_title = font(44)
    f_label = font(28)
    f_value = font(30)
    f_src = font(20)

    y = 52
    for line in wrap(title, f_title, W - 120, d):
        d.text((60, y), line, font=f_title, fill=INK)
        y += 54

    top = y + 34
    left, right = 60, W - 60
    max_val = max(v for _, v in data) or 1.0
    row_h = min(96, (H - top - 90) // max(1, len(data)))
    bar_h = int(row_h * 0.5)
    label_w = max(d.textlength(lbl, font=f_label) for lbl, _ in data)
    bar_x = int(left + label_w + 24)
    bar_max = int(right - bar_x - 120)

    for idx, (label, value) in enumerate(data):
        cy = top + idx * row_h
        d.text((left, cy + (bar_h - 30) / 2), label, font=f_label, fill=INK)
        width = int(bar_max * (value / max_val))
        color = bar1 if idx == 0 else bar2
        d.rounded_rectangle([bar_x, cy, bar_x + max(6, width), cy + bar_h], radius=8, fill=color)
        text = ("%g" % value).replace(".", ",") + ((" " + unit) if unit else "")
        d.text((bar_x + max(6, width) + 14, cy + (bar_h - 30) / 2), text, font=f_value, fill=INK)

    d.line([60, H - 62, W - 60, H - 62], fill=(226, 232, 240), width=2)
    d.text((60, H - 46), "Источник: " + source if source else "Понятно про", font=f_src, fill=MUTED)
    d.text((W - 230, H - 46), "ponjatno-pro.ru", font=f_src, fill=MUTED)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / (slug + ".png")
    img.save(out, "PNG", optimize=True)
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--unit", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--theme", default="light", choices=["light", "newyear"])
    args = ap.parse_args()
    data = parse_data(args.data)
    out = render(args.slug, args.title, data, args.unit, args.source, args.theme)
    rel = "/" + out.relative_to(ROOT).as_posix()
    print("готово:", out)
    print("в статью:")
    print("![%s](%s)" % (args.title, rel))


if __name__ == "__main__":
    main()
