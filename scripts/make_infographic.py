#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инфографика к статье в стиле канала «Понятно про».

    python scripts/make_infographic.py --slug igrovye-podpiski-2027 \
        --title "PS Plus: цена месяца, $" \
        --data "Essential=10.99;Extra=16.99;Premium=19.99" \
        --unit "$" --source "rutab.net, 21.05.2026"

Цветовая гамма берётся из рубрики статьи (тот же стиль, что у обложек):
игры — розовый, работа и доход — синий, дом и быт — зелёный,
авто — оранжевый, нейросети — фиолетовый, Новый год — красный.
Рубрика определяется по пути content/<rubric>/<slug>.md.

Результат: static/img/<slug>.png
Вставка в статью: ![подпись](/static/img/<slug>.png)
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

# (верхний цвет, нижний цвет, акцент) — как в make_cover.py
RUBRIC_STYLE = {
    "novosti": ((71, 85, 105), (15, 23, 42), (203, 213, 225)),
    "rabota-i-dohod": ((37, 99, 235), (9, 20, 46), (147, 197, 253)),
    "ii-instrumenty": ((124, 58, 237), (28, 17, 64), (196, 181, 253)),
    "dom-i-byt": ((5, 150, 105), (4, 47, 42), (167, 243, 208)),
    "karta-i-put": ((234, 88, 12), (59, 18, 4), (253, 186, 116)),
    "igry": ((236, 72, 153), (40, 10, 55), (253, 186, 216)),
    "muzyka": ((6, 182, 212), (8, 34, 55), (165, 243, 252)),
    "novyj-god": ((220, 38, 38), (40, 10, 10), (253, 224, 71)),
}
RUBRIC_TITLES = {
    "rabota-i-dohod": "Работа и доход", "ii-instrumenty": "Нейросети и ИИ",
    "dom-i-byt": "Дом и быт", "karta-i-put": "Авто и путь", "igry": "Игры",
    "muzyka": "Музыка", "novyj-god": "Новый год",
}
DEFAULT_STYLE = ((26, 86, 219), (15, 23, 42), (191, 219, 254))
WHITE = (255, 255, 255)
BRAND = "ПОНЯТНО ПРО"

BOLD = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
REG = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
       "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def font(cands, size):
    for path in cands:
        if pathlib.Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def rubric_of(slug: str) -> str:
    import re as _re
    for p in (ROOT / "content").rglob(slug + ".md"):
        txt = p.read_text(encoding="utf-8", errors="replace")
        m = _re.search(r"^title:\s*(.+)$", txt, _re.M)
        title = (m.group(1) if m else "")
        if _re.search(r"новогод|новый год|ёлк|елк|подарк|празднич|каникул|оливье", title.lower()):
            return "novyj-god"
        return p.parent.name
    return ""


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


def mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def render(slug, title, data, unit, source, rubric=""):
    top, bottom, accent = RUBRIC_STYLE.get(rubric, DEFAULT_STYLE)
    rnd = random.Random(slug)
    img = gradient(top, bottom).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # лёгкие круги-акценты фона, как в обложках
    for _ in range(4):
        cx, cy = rnd.randint(0, W), rnd.randint(0, H)
        r = rnd.randint(80, 220)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent + (14,))

    # тонкая линия-акцент сверху
    d.rectangle([0, 0, W, 10], fill=accent + (230,))

    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)

    f_brand = font(BOLD, 22)
    f_title = font(BOLD, 44)
    f_label = font(REG, 28)
    f_value = font(BOLD, 32)
    f_src = font(REG, 19)
    f_rub = font(REG, 20)

    d.text((64, 40), BRAND, font=f_brand, fill=accent)
    if rubric in RUBRIC_TITLES:
        tw = d.textlength(BRAND, font=f_brand)
        d.text((64 + tw + 14, 42), "· " + RUBRIC_TITLES[rubric], font=f_rub,
               fill=(255, 255, 255, 190))

    y = 96
    for line in wrap(title, f_title, W - 128, d)[:2]:
        d.text((64, y), line, font=f_title, fill=WHITE)
        y += 56

    top_y = y + 44
    left, right = 64, W - 64
    max_val = max(v for _, v in data) or 1.0
    row_h = min(92, (H - top_y - 96) // max(1, len(data)))
    bar_h = int(row_h * 0.48)
    label_w = max(d.textlength(lbl, font=f_label) for lbl, _ in data)
    value_w = max(d.textlength(("%g" % v).replace(".", ",") + ((" " + unit) if unit else ""),
                          font=f_value) for _, v in data)
    bar_x = int(left + label_w + 26)
    bar_max = int(right - bar_x - value_w - 22)

    for idx, (label, value) in enumerate(data):
        cy = top_y + idx * row_h
        d.text((left, cy + (bar_h - 30) / 2), label, font=f_label, fill=WHITE)
        width = int(bar_max * (value / max_val))
        color = accent if idx == 0 else mix(accent, (255, 255, 255), 0.25 + 0.1 * idx)
        d.rounded_rectangle([bar_x, cy, bar_x + max(8, width), cy + bar_h],
                            radius=bar_h // 2, fill=color + (240,))
        text = ("%g" % value).replace(".", ",") + ((" " + unit) if unit else "")
        d.text((bar_x + max(8, width) + 16, cy + (bar_h - 32) / 2), text,
               font=f_value, fill=WHITE)

    d.line([64, H - 64, W - 64, H - 64], fill=(255, 255, 255, 60), width=1)
    d.text((64, H - 48), "Источник: " + source if source else "Понятно про",
           font=f_src, fill=(255, 255, 255, 190))
    d.text((W - 250, H - 48), "ponjatno-pro.ru", font=f_src, fill=(255, 255, 255, 190))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / (slug + ".png")
    img.convert("RGB").save(out, "PNG", optimize=True)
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
    ap.add_argument("--rubric", default="")
    a = ap.parse_args()
    rubric = a.rubric or rubric_of(a.slug)
    data = parse_data(a.data)
    out = render(a.slug, a.title, data, a.unit, a.source, rubric)
    rel = "/" + out.relative_to(ROOT).as_posix()
    print("готово:", out, "| рубрика:", rubric or "по умолчанию")
    print("в статью:")
    print("![%s](%s)" % (a.title, rel))


if __name__ == "__main__":
    main()
