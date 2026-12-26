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

# Мягкие праздничные круги и затемнённая полоса для подписей.
od.ellipse((930, -190, 1430, 310), fill=(253, 224, 71, 18))
od.ellipse((-260, 430, 330, 1020), fill=(253, 224, 71, 11))
od.rectangle((0, 556, 1200, 675), fill=(0, 0, 0, 68))

left, right = 60, 60
gap = 38
card_y, card_h = 228, 302
card_w = (1200 - left - right - 2 * gap) // 3

for i in range(3):
    x = left + i * (card_w + gap)
    fill = (255, 255, 255, 30) if i == 1 else (255, 255, 255, 19)
    outline = (253, 224, 71, 175) if i == 1 else (255, 255, 255, 70)
    od.rounded_rectangle((x, card_y, x + card_w, card_y + card_h), radius=24,
                         fill=fill, outline=outline, width=2)
    od.rounded_rectangle((x + 25, card_y + 23, x + 90, card_y + 29), radius=3,
                         fill=accent)
    # Стрелка между карточками: путь идёт слева направо.
    if i < 2:
        ax = x + card_w + 10
        ay = card_y + card_h // 2 - 2
        od.line((ax, ay, ax + 13, ay), fill=(255, 225, 155, 230), width=4)
        od.polygon([(ax + 10, ay - 8), (ax + 21, ay), (ax + 10, ay + 8)],
                   fill=(255, 225, 155, 230))

img = Image.alpha_composite(img, overlay).convert("RGB")
d = ImageDraw.Draw(img)

# Шапка в стиле других карточек «Понятно про».
d.text((60, 36), "НОВЫЙ ГОД  •  ДОСТАВКА", font=font(BOLD, 21), fill=accent)
br = "ПОНЯТНО ПРО"
bf = font(BOLD, 23)
d.text((1140 - d.textlength(br, font=bf), 36), br, font=bf, fill=(255, 246, 222))
dr = "26.12.2026"
df = font(BOLD, 18)
d.text((1140 - d.textlength(dr, font=df), 70), dr, font=df, fill=(255, 225, 160))

headline = "Когда подарок придёт?"
hf = font(BOLD, 64)
while d.textlength(headline, font=hf) > 1050 and hf.size > 44:
    hf = font(BOLD, hf.size - 1)
d.text((60, 80), headline, font=hf, fill=(255, 255, 255))
d.text((62, 162), "Три отрезка пути — и один праздничный дедлайн.",
       font=font(REG, 29), fill=(255, 237, 190))

cards = [
    ("1  •  ПРОДАВЕЦ", "Передать товар",
     "Срок начинается не с кнопки «Купить», а с передачи заказа службе доставки."),
    ("2  •  ПЕРЕВОЗКА", "Посчитать дни",
     "Скорость зависит от маршрута и тарифа. День приёма и нерабочие дни не считайте."),
    ("3  •  ВЫДАЧА", "Успеть забрать",
     "Получатель, часы пункта и срок хранения решают, окажется ли подарок в руках."),
]

for i, (label, title, body) in enumerate(cards):
    x = left + i * (card_w + gap)
    ix = x + 26
    maxw = card_w - 52
    d.text((ix, card_y + 45), label, font=font(BOLD, 21), fill=accent)
    tf = font(BOLD, 34)
    while d.textlength(title, font=tf) > maxw and tf.size > 24:
        tf = font(BOLD, tf.size - 1)
    d.text((ix, card_y + 84), title, font=tf, fill=(255, 255, 255))
    bf = font(REG, 24)
    y = card_y + 148
    for line in wrap(body, bf, maxw, d)[:5]:
        d.text((ix, y), line, font=bf, fill=(255, 238, 205))
        y += 30

ff = font(REG, 18)
lines = [
    "Цепочка важнее витрины: продавец → перевозка → выдача. Считайте назад от момента вручения.",
    "КСЭ (04.12.2026): после 20 декабря внутри России возможен перенос на январь 2027 года. Это условия одного сервиса.",
    "Почта России: день приёма и нерабочие дни не входят в контрольный срок. Иллюстрация: «Понятно про».",
]
for y, line in zip((573, 600, 627), lines):
    while d.textlength(line, font=ff) > 1080 and ff.size > 14:
        ff = font(REG, ff.size - 1)
    d.text((60, y), line, font=ff, fill=(255, 226, 174))

out = ROOT / "static" / "img" / "novogodnie-podarki-onlajn.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size, "footer", ff.size, max(d.textlength(line, font=ff) for line in lines))
