from pathlib import Path
from PIL import Image, ImageDraw
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from make_infographic import RUBRIC_STYLE, gradient, wrap, font, BOLD, REG

top, bottom, accent = RUBRIC_STYLE["dom-i-byt"]
img = gradient(top, bottom).convert("RGBA")
overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)

# Мягкие декоративные пятна, не мешающие тексту.
od.ellipse((905, -145, 1370, 320), fill=(167, 243, 208, 24))
od.ellipse((-220, 470, 300, 990), fill=(167, 243, 208, 14))

card_y, card_h = 244, 332
gap, left, right = 22, 68, 68
card_w = (1200 - left - right - 2 * gap) // 3

for i in range(3):
    x = left + i * (card_w + gap)
    od.rounded_rectangle((x, card_y, x + card_w, card_y + card_h), radius=24,
                         fill=(255, 255, 255, 24), outline=(167, 243, 208, 80), width=2)
    od.rounded_rectangle((x + 26, card_y + 27, x + 88, card_y + 33), radius=3,
                         fill=(167, 243, 208, 255))

img = Image.alpha_composite(img, overlay).convert("RGB")
d = ImageDraw.Draw(img)

d.text((68, 42), "ДОМ И БЫТ  •  ИНСТРУКЦИЯ", font=font(BOLD, 23), fill=accent)
br = "ПОНЯТНО ПРО"
bf = font(BOLD, 23)
d.text((1132 - d.textlength(br, font=bf), 42), br, font=bf, fill=(225, 245, 235))

d.text((67, 92), "Цена кухни: 6 проверок", font=font(BOLD, 70), fill=(255, 255, 255))
d.text((69, 183), "Три цифры, которые стоит проверить до аванса", font=font(REG, 29), fill=(215, 244, 232))

cards = [
    ("УСЛОВНЫЙ ПРИМЕР", "240 000 ₽", 46,
     "3 п.м. × 80 000 ₽/п.м. Это база, а не полная смета."),
    ("НЕУСТОЙКА ЗА ПРОСРОЧКУ", "3% в день", 46,
     "От цены работы за каждый день просрочки по договору на изготовление мебели."),
    ("ПРОВЕРОК ДО АВАНСА", "6", 70,
     "Материалы, фурнитура, замер, проект, договор, полная сумма."),
]

for i, (label, value, size, body) in enumerate(cards):
    x = left + i * (card_w + gap)
    ix = x + 27
    maxw = card_w - 54
    d.text((ix, card_y + 49), label, font=font(BOLD, 20), fill=accent)
    vf = font(BOLD, size)
    while d.textlength(value, font=vf) > maxw and size > 30:
        size -= 1
        vf = font(BOLD, size)
    d.text((ix, card_y + 88), value, font=vf, fill=(255, 255, 255))
    bf = font(REG, 25)
    y = card_y + 175
    for line in wrap(body, bf, maxw, d)[:5]:
        d.text((ix, y), line, font=bf, fill=(224, 244, 235))
        y += 30

footer = "Расчёт: «Понятно про» · Источники: Роспотребнадзор, 05.04.2026; ГИС ЗПП, 13.02.2026"
ff = font(REG, 18)
if d.textlength(footer, font=ff) > 1064:
    ff = font(REG, 17)
d.text((68, 609), footer, font=ff, fill=(188, 228, 214))
d.text((68, 638), "Цифры условные. Проверяйте свой договор и смету.", font=font(REG, 18), fill=(188, 228, 214))
dr = "25.12.2026"
df = font(BOLD, 18)
d.text((1132 - d.textlength(dr, font=df), 638), dr, font=df, fill=accent)

out = ROOT / "static" / "img" / "kak-vybrat-kuhonnyj-garnitur.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size)
