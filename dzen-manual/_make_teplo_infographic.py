# -*- coding: utf-8 -*-
"""Инфографика к новости о счётчиках тепла при вертикальной разводке."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "img" / "schetchiki-tepla-vertikalnaya-razvodka-2027.png"
W, H = 1200, 675
TOP = (71, 85, 105)
BOTTOM = (15, 23, 42)
ACCENT = (203, 213, 225)
WHITE = (255, 255, 255)


def font(bold, size):
    p = r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"
    return ImageFont.truetype(p, size)


def wrap(text, fnt, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if fnt.getlength(cand) <= width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


img = Image.new("RGB", (W, H), BOTTOM)
px = img.load()
for y in range(H):
    t = y / (H - 1)
    c = tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
    for x in range(W):
        px[x, y] = c
img = img.convert("RGBA")

# Мягкие полупрозрачные круги, как в обложках рубрики.
overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)
for cx, cy, r, a in [(410, 95, 105, 16), (905, 55, 120, 16), (25, 650, 120, 15),
                     (1160, 640, 115, 14), (640, 565, 190, 8)]:
    od.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, a))
img = Image.alpha_composite(img, overlay)

d = ImageDraw.Draw(img, "RGBA")

# Логотип
d.text((66, 42), "ПОНЯТНО ПРО", font=font(True, 23), fill=(220, 228, 238))

# Заголовок
title_fnt = font(True, 43)
d.text((66, 86), "Кому счётчик тепла обязателен", font=title_fnt, fill=WHITE)
d.text((66, 138), "с 30 декабря 2026 года", font=title_fnt, fill=WHITE)

# Карточки
card_top, card_bottom = 216, 522
cards = [
    (66, "ВЕРТИКАЛЬНАЯ РАЗВОДКА", "Счётчик не обязателен",
     "Стояки проходят через все этажи. Радиаторы подключены к стоякам, единого ввода в квартиру нет — измерить тепло отдельной квартиры счётчиком нельзя.",
     "Можно ставить распределители тепла на радиаторах"),
    (614, "ГОРИЗОНТАЛЬНАЯ РАЗВОДКА", "Счётчик обязателен",
     "Один ввод тепла в квартиру: теплоноситель идёт к радиаторам помещения, не проходя через другие помещения.",
     "Поквартирный прибор учёта по-прежнему нужен"),
]
for x, label, status, body, badge in cards:
    w = 520
    # Полупрозрачные плашки рисуем на отдельном слое и накладываем до текста.
    shapes = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shapes)
    sd.rounded_rectangle((x, card_top, x + w, card_bottom), radius=22,
                         fill=(255, 255, 255, 18), outline=(203, 213, 225, 80), width=1)
    by = card_bottom - 58
    sd.rounded_rectangle((x + 22, by, x + w - 22, card_bottom - 18), radius=10,
                         fill=(203, 213, 225, 34))
    img = Image.alpha_composite(img, shapes)
    d = ImageDraw.Draw(img)
    # цветная полоса у верхнего края карточки
    d.rounded_rectangle((x + 26, card_top + 24, x + 32, card_top + 62), radius=3,
                        fill=ACCENT)
    d.text((x + 46, card_top + 24), label, font=font(True, 20), fill=ACCENT)
    d.text((x + 26, card_top + 66), status, font=font(True, 34), fill=WHITE)
    yy = card_top + 122
    body_fnt = font(False, 21)
    for line in wrap(body, body_fnt, w - 52):
        d.text((x + 26, yy), line, font=body_fnt, fill=(229, 235, 244))
        yy += 27
    badge_fnt = font(True, 18)
    bw = badge_fnt.getlength(badge)
    d.text((x + (w - bw) / 2, by + 8), badge, font=badge_fnt, fill=ACCENT)

# Общая строка про общедомовой счётчик
bar_top, bar_bottom = 542, 596
shapes = Image.new("RGBA", (W, H), (0, 0, 0, 0))
sd = ImageDraw.Draw(shapes)
sd.rounded_rectangle((66, bar_top, 1134, bar_bottom), radius=14,
                     fill=(203, 213, 225, 30), outline=(203, 213, 225, 80), width=1)
img = Image.alpha_composite(img, shapes)
d = ImageDraw.Draw(img)
bar_fnt = font(True, 25)
bar_text = "Общедомовой счётчик тепла остаётся обязательным при любой разводке"
bw = bar_fnt.getlength(bar_text)
d.text(((W - bw) / 2, bar_top + 13), bar_text, font=bar_fnt, fill=WHITE)

# Футер
d.line((66, 612, 1134, 612), fill=(148, 163, 184), width=1)
src_fnt = font(False, 16)
d.text((66, 626), "Источник: законопроект № 1212352-8; «Российская газета»; Совет Федерации",
       font=src_fnt, fill=(203, 213, 225))
site = "ponjatno-pro.ru"
sw = src_fnt.getlength(site)
d.text((1134 - sw, 626), site, font=src_fnt, fill=(203, 213, 225))

OUT.parent.mkdir(parents=True, exist_ok=True)
img.convert("RGB").save(OUT, "PNG", optimize=True)
print(OUT, OUT.stat().st_size)
