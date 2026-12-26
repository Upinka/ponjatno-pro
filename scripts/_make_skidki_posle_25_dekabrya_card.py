from pathlib import Path
from PIL import Image, ImageDraw
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from make_infographic import RUBRIC_STYLE, gradient, wrap, font, BOLD, REG


top, bottom, accent = RUBRIC_STYLE["novyj-god"]
img = gradient(top, bottom).convert("RGBA")
overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)

od.ellipse((910, -170, 1400, 320), fill=(253, 224, 71, 18))
od.ellipse((-240, 470, 320, 1030), fill=(253, 224, 71, 12))
od.rectangle((0, 570, 1200, 675), fill=(0, 0, 0, 54))

card_y, card_h = 238, 318
gap, left, right = 22, 68, 68
card_w = (1200 - left - right - 2 * gap) // 3

for i in range(3):
    x = left + i * (card_w + gap)
    outline = (253, 224, 71, 165) if i == 2 else (255, 255, 255, 72)
    fill = (255, 255, 255, 32) if i == 2 else (255, 255, 255, 20)
    od.rounded_rectangle((x, card_y, x + card_w, card_y + card_h), radius=24,
                         fill=fill, outline=outline, width=2)
    od.rounded_rectangle((x + 26, card_y + 26, x + 88, card_y + 32), radius=3,
                         fill=accent)

img = Image.alpha_composite(img, overlay).convert("RGB")
d = ImageDraw.Draw(img)

d.text((68, 39), "НОВЫЙ ГОД  •  РАЗБОР ЦЕН", font=font(BOLD, 22), fill=accent)
br = "ПОНЯТНО ПРО"
bf = font(BOLD, 23)
d.text((1132 - d.textlength(br, font=bf), 39), br, font=bf, fill=(255, 246, 222))
dr = "26.12.2026"
df = font(BOLD, 18)
d.text((1132 - d.textlength(dr, font=df), 74), dr, font=df, fill=(255, 225, 160))

d.text((67, 88), "Скидка после 25 декабря", font=font(BOLD, 67), fill=(255, 255, 255))
d.text((69, 178), "Три цены одного товара. Пример условный.", font=font(REG, 29),
       fill=(255, 237, 190))

cards = [
    ("В ОКТЯБРЕ", "12 990 ₽", 57,
     "Обычная цена до ноябрьского повышения."),
    ("В НОЯБРЕ", "15 990 ₽", 57,
     "Цена выросла на 3 000 ₽. Это будущая зачёркнутая цена."),
    ("26 ДЕКАБРЯ", "14 990 ₽", 57,
     "Зачёркнуто 15 990 ₽. Скидка от неё — 6,3%, но товар всё ещё дороже октября."),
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
    d.text((ix, card_y + 86), value, font=vf, fill=(255, 255, 255))
    bf = font(REG, 24)
    y = card_y + 170
    for line in wrap(body, bf, maxw, d)[:5]:
        d.text((ix, y), line, font=bf, fill=(255, 238, 205))
        y += 29

ff = font(REG, 18)
lines = [
    "Пример условный. Расчёт: (15 990 − 14 990) ÷ 15 990 × 100 = 6,3% — скидка от зачёркнутой цены.",
    "Но к октябрю: +2 000 ₽, или +15,4%. Сравнивайте с обычной ценой, а не только с «старой».",
    "О ноябрьском повышении цен — «Аргументы и факты», 24.12.2026. Иллюстрация: «Понятно про».",
]
for y, line in zip((586, 613, 640), lines):
    while d.textlength(line, font=ff) > 1064 and ff.size > 14:
        ff = font(REG, ff.size - 1)
    d.text((68, y), line, font=ff, fill=(255, 226, 174))

out = ROOT / "static" / "img" / "skidki-posle-25-dekabrya.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size, "footer", ff.size, max(d.textlength(line, font=ff) for line in lines))
