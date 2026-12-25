from pathlib import Path
from PIL import Image, ImageDraw
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from make_infographic import RUBRIC_STYLE, gradient, wrap, font, BOLD, REG

top, bottom, accent = RUBRIC_STYLE["rabota-i-dohod"]
img = gradient(top, bottom).convert("RGBA")
overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)

od.ellipse((900, -155, 1380, 325), fill=(191, 219, 254, 26))
od.ellipse((-230, 470, 310, 1010), fill=(191, 219, 254, 16))

card_y, card_h = 246, 330
gap, left, right = 22, 68, 68
card_w = (1200 - left - right - 2 * gap) // 3

for i in range(3):
    x = left + i * (card_w + gap)
    od.rounded_rectangle((x, card_y, x + card_w, card_y + card_h), radius=24,
                         fill=(255, 255, 255, 23), outline=(147, 197, 253, 95), width=2)
    od.rounded_rectangle((x + 26, card_y + 27, x + 88, card_y + 33), radius=3,
                         fill=accent)

img = Image.alpha_composite(img, overlay).convert("RGB")
d = ImageDraw.Draw(img)

d.text((68, 40), "РАБОТА И ДОХОД  •  РАЗБОР", font=font(BOLD, 23), fill=accent)
br = "ПОНЯТНО ПРО"
bf = font(BOLD, 23)
d.text((1132 - d.textlength(br, font=bf), 40), br, font=bf, fill=(225, 238, 255))
dr = "25.12.2026"
df = font(BOLD, 18)
d.text((1132 - d.textlength(dr, font=df), 75), dr, font=df, fill=(178, 211, 255))

d.text((67, 91), "ПДС с 2027: 5 проверок", font=font(BOLD, 70), fill=(255, 255, 255))
d.text((69, 182), "Что изменится для накоплений и что проверить заранее",
       font=font(REG, 29), fill=(215, 232, 255))

cards = [
    ("МАСШТАБ: ОЦЕНКА", "≈ 71 млн", 60,
     "россиян имеют пенсионные накопления — оценка представителя НПФ, а не статистика."),
    ("СТАРТ ПЕРЕВОДА", "01.04.2027", 46,
     "Автоматически, без заявления: счёт ПДС откроют в силу закона."),
    ("ВЫБОР ФОНДА", "2 года", 64,
     "С 01.04.2027 по 31.03.2029 можно перейти в другой НПФ."),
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
    y = card_y + 171
    for line in wrap(body, bf, maxw, d)[:5]:
        d.text((ix, y), line, font=bf, fill=(223, 236, 255))
        y += 30

ff = font(REG, 18)
line1 = "Источники: Банк России, 22.12.2026; «Российская газета», 02.11.2026."
line2 = "Классический ПДС: личные взносы до 36 000 ₽ в год × 10 лет; софинансирование — только на них."
while d.textlength(line2, font=ff) > 1064 and ff.size > 15:
    ff = font(REG, ff.size - 1)
d.text((68, 601), line1, font=ff, fill=(185, 214, 252))
d.text((68, 630), line2, font=ff, fill=(185, 214, 252))

out = ROOT / "static" / "img" / "pensionnye-nakopleniya-pds-2027.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size, "title", d.textlength("ПДС с 2027: 5 проверок", font=font(BOLD, 70)),
      "footer", ff.size, d.textlength(line2, font=ff))
