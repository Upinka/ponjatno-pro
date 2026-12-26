from pathlib import Path
from PIL import Image, ImageDraw
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from make_infographic import RUBRIC_STYLE, gradient, wrap, font, BOLD, REG


top, bottom, accent = RUBRIC_STYLE["karta-i-put"]
img = gradient(top, bottom).convert("RGBA")
overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)

# Мягкие круги и затемнённые полосы — в палитре рубрики «Карта и путь».
od.ellipse((930, -210, 1440, 300), fill=(255, 206, 134, 18))
od.ellipse((-280, 390, 310, 980), fill=(255, 181, 95, 12))
od.rectangle((0, 563, 1200, 675), fill=(0, 0, 0, 78))
od.rounded_rectangle((60, 193, 1140, 252), radius=18,
                     fill=(0, 0, 0, 54), outline=(253, 186, 116, 120), width=2)

left, right = 60, 60
gap = 24
card_y, card_h = 277, 270
card_w = (1200 - left - right - 2 * gap) // 3

for i in range(3):
    x = left + i * (card_w + gap)
    fill = (255, 255, 255, 22) if i != 2 else (0, 0, 0, 44)
    outline = (255, 210, 160, 130) if i != 2 else (253, 186, 116, 205)
    od.rounded_rectangle((x, card_y, x + card_w, card_y + card_h), radius=22,
                         fill=fill, outline=outline, width=2)
    od.rounded_rectangle((x + 24, card_y + 23, x + 76, card_y + 28), radius=3,
                         fill=accent)

img = Image.alpha_composite(img, overlay).convert("RGB")
d = ImageDraw.Draw(img)


def fit(text, weight, size, maxw, minsize=18):
    f = font(weight, size)
    while d.textlength(text, font=f) > maxw and f.size > minsize:
        f = font(weight, f.size - 1)
    return f


# Шапка.
d.text((60, 34), "ПОНЯТНО ПРО  •  АВТО И ПУТЬ", font=font(BOLD, 21), fill=accent)
brand = "ponjatno-pro.ru"
bf = font(BOLD, 18)
d.text((1140 - d.textlength(brand, font=bf), 38), brand, font=bf, fill=(255, 232, 205))

headline = "Кресло, ремень и штраф"
hf = fit(headline, BOLD, 62, 1060)
d.text((60, 75), headline, font=hf, fill=(255, 255, 255))
subtitle = "Что действует в 2026 году: устройство, возраст, сумма"
d.text((62, 153), subtitle, font=font(REG, 28), fill=(255, 236, 210))

ribbon = "С 26 июля 2025 года: лямки, адаптеры и накладки на ремни — не ДУУ."
rf = fit(ribbon, BOLD, 27, 1020, 22)
d.text((84, 207), ribbon, font=rf, fill=(255, 244, 229))

cards = [
    ("ДО 7 ЛЕТ", "Только ДУУ",
     "И сзади, и спереди — только ДУУ, подходящее по весу и росту."),
    ("7–11 ЛЕТ ВКЛЮЧИТЕЛЬНО", "ДУУ или ремень",
     "На заднем сиденье — ДУУ или штатный ремень. Впереди — только ДУУ."),
    ("С 9 ЯНВАРЯ 2026", "5 000 ₽ водителю",
     "За нарушение правил перевозки детей. Прежний штраф — 3 000 ₽."),
]

for i, (label, title, body) in enumerate(cards):
    x = left + i * (card_w + gap)
    ix = x + 25
    maxw = card_w - 50
    lf = fit(label, BOLD, 21, maxw)
    d.text((ix, card_y + 42), label, font=lf, fill=accent)
    tf = fit(title, BOLD, 38, maxw, 28)
    d.text((ix, card_y + 85), title, font=tf, fill=(255, 255, 255))
    bf = font(REG, 23 if i == 2 else 24)
    lines = wrap(body, bf, maxw, d)
    y = card_y + 144
    for line in lines:
        d.text((ix, y), line, font=bf, fill=(255, 237, 214))
        y += 30
    print("card", i + 1, "label", lf.size, "title", tf.size, "lines", len(lines), "end", y)

ff = font(REG, 18)
lines = [
    "ДУУ — детское удерживающее устройство. Адаптеры, лямки и накладки — не ДУУ.",
    "Штраф водителю с 9 января 2026 года — 5 000 ₽. Основания: п. 22.9 ПДД РФ, ч. 3 ст. 12.23 КоАП РФ.",
    "Иллюстрация: «Понятно про»  •  26.12.2026  •  ponjatno-pro.ru",
]
for y, line in zip((574, 602, 634), lines):
    while d.textlength(line, font=ff) > 1080 and ff.size > 14:
        ff = font(REG, ff.size - 1)
    d.text((60, y), line, font=ff, fill=(255, 224, 184))

out = ROOT / "static" / "img" / "shtraf-za-kreslo-2026.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size, "footer", ff.size, "max footer", max(d.textlength(line, font=ff) for line in lines))
