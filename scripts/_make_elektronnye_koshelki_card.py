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

d.text((68, 40), "РАБОТА И ДОХОД  •  ИНСТРУКЦИЯ", font=font(BOLD, 23), fill=accent)
br = "ПОНЯТНО ПРО"
bf = font(BOLD, 23)
d.text((1132 - d.textlength(br, font=bf), 40), br, font=bf, fill=(225, 238, 255))
dr = "26.12.2026"
df = font(BOLD, 18)
d.text((1132 - d.textlength(dr, font=df), 75), dr, font=df, fill=(178, 211, 255))

d.text((67, 91), "Какие кошельки застрахуют", font=font(BOLD, 70), fill=(255, 255, 255))
d.text((69, 182), "С 1 февраля 2027: три условия защиты кошелька",
       font=font(REG, 29), fill=(215, 232, 255))

cards = [
    ("ГДЕ ОТКРЫТ КОШЕЛЁК", "В банке", 60,
     "Небанковские сервисы, например ООО НКО «ЮМани», под новую гарантию не подпадают."),
    ("КТО ПОЛУЧИТ ЗАЩИТУ", "Идентификация", 40,
     "Подойдёт полная или упрощённая идентификация владельца."),
    ("СТАНДАРТНЫЙ ЛИМИТ", "1,4 млн ₽", 60,
     "На владельца в одном банке — общий с вкладами и счетами."),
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
line1 = "Источники: Банк России, 21.07.2026; 317-ФЗ, опубликован 04.08.2026."
line2 = "Страховой случай должен наступить после 01.02.2027. Защита не действует задним числом."
while d.textlength(line2, font=ff) > 1064 and ff.size > 15:
    ff = font(REG, ff.size - 1)
d.text((68, 601), line1, font=ff, fill=(185, 214, 252))
d.text((68, 630), line2, font=ff, fill=(185, 214, 252))

out = ROOT / "static" / "img" / "elektronnye-koshelki-strahovanie-2027.png"
out.parent.mkdir(parents=True, exist_ok=True)
img.save(out, "PNG", optimize=True)
print(out, img.size, "footer", ff.size, d.textlength(line2, font=ff))
