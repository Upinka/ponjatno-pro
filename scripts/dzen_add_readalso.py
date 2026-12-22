#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавляет блок «Читайте также» со ссылками на сайт в уже опубликованные
Дзен-статьи, у которых его нет (топовые по просмотрам старые статьи).

Схема: берём текущий contentState публикации, дописываем в конец три блока
(жирный заголовок «Читайте также:» + два пункта-ссылки), затем отправляем
`update-publication-content-and-publish` (та же ручка, что чинит обложку уже
опубликованного материала — см. repair_published_cover в dzen_publish_api.py).

Запуск:
    python scripts/dzen_add_readalso.py            # dry-run: что и куда добавим
    python scripts/dzen_add_readalso.py --apply    # применить (по одной, с проверкой)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa: E402

BACKUP_DIR = ROOT / "dzen-manual" / "content-backups"

SITE = "https://ponjatno-pro.ru"

# pubid -> [(anchor, url), ...] — две ссылки на материалы сайта по теме.
TARGETS: dict[str, list[tuple[str, str]]] = {
    # Возврат новогодних подарков и билетов (4110 просмотров 20.12)
    "6b2248e3b5c14427cb653267": [
        ("Подарки без переплаты: 7 идей до 2000 рублей",
         SITE + "/novyj-god/podarki-bez-pereplaty/"),
        ("Новогодний бюджет: 37 300 ₽ в среднем и 7 300 ₽ сверху",
         SITE + "/novyj-god/novogodnij-bjudzhet-instrukciya/"),
    ],
    # Компенсация за капремонт с 70 лет (3614 просмотров)
    "6b2149940ca1881ceb55d477": [
        ("Капремонт: как проверить долг и не платить дважды",
         SITE + "/dom-i-byt/kapremont-zadolzhennost-kak-proverit/"),
        ("Субсидия на ЖКХ: как посчитать право и оформить без ошибок",
         SITE + "/dom-i-byt/subsidiya-zhkh-2027/"),
    ],
    # Сантехник в квитанции ЖКХ (2316 просмотров)
    "6b20e66f0d749520bfa1c1b4": [
        ("Как читать квитанцию ЖКХ: за что вы платите и что можно оспорить",
         SITE + "/dom-i-byt/kak-chitat-kvitanciyu-zhkh/"),
        ("ЖКХ по метражу: почему за большую квартиру платить придётся больше",
         SITE + "/dom-i-byt/zhkh-plata-za-ploshhad/"),
    ],
    # Подросток и разговор (2067 просмотров)
    "6b21b49f738a5451d91dcf99": [
        ("Тревога: 5 техник, которые работают за 5 минут, и когда нужен врач",
         SITE + "/dom-i-byt/kak-spravlyatsya-s-trevogoj/"),
        ("Игры для детей: на что смотреть родителям",
         SITE + "/igry/igry-dlja-detej/"),
    ],
    # Как уменьшить расход воды (1239 просмотров)
    "6b263c8806240030dd025d09": [
        ("Поверка счётчиков: как не платить дважды и не попасть на штраф",
         SITE + "/dom-i-byt/poverka-schetchikov-bez-pereplat/"),
        ("Тарифы ЖКХ 2027: на сколько вырастут и что делать",
         SITE + "/dom-i-byt/zhkh-tarify-2027-inflyaciya/"),
    ],
    # --- вторая волна: следующие по просмотрам 20.12 (1038, 966, 858, 317, 308) ---
    # Подрядчик на ремонт
    "6b21b0faf3691f4baa37950e": [
        ("Как выбрать мастера для ремонта: 8 вопросов до подписания сметы",
         SITE + "/dom-i-byt/kak-vybrat-mastera-dlya-remonta/"),
        ("Ремонт ванной в 2027: из чего складывается смета",
         SITE + "/dom-i-byt/remont-vannoj-komnaty-ceny-2027/"),
    ],
    # Ламинат в 2027
    "6b21b4bf33e57e7910f74f7f": [
        ("Как выбрать плитку для кухни: 6 параметров",
         SITE + "/dom-i-byt/kak-vybrat-plitku/"),
        ("Покраска стен своими руками: что купить и как не испортить",
         SITE + "/dom-i-byt/remont-kraski-sten/"),
    ],
    # Сухие завтраки
    "6b21b2e8b5c14427cba9f36a": [
        ("Сроки годности: что означает дата на упаковке",
         SITE + "/dom-i-byt/pamyatka-po-srokam-godnosti/"),
        ("Продукты на неделю: как уложиться в 5 000 ₽",
         SITE + "/dom-i-byt/kupit-produkty-na-nedelyu-deshevo/"),
    ],
    # Почему зимой овощи дорожают
    "6b21b379690e573d0dc94aa0": [
        ("Почему яйца и курица дорожают: 114,62 ₽ за десяток",
         SITE + "/dom-i-byt/ceny-na-kuricu-yaica-2027/"),
        ("Хранение овощей зимой: температуры, ящики и ошибки",
         SITE + "/dom-i-byt/hranenie-ovoshhej-zimoj-kvartira-balkon/"),
    ],
    # Кухонные лайфхаки
    "6b263b06260f1565b5c5555f": [
        ("Ужин за 30 минут: 7 блюд из простых продуктов",
         SITE + "/dom-i-byt/prostye-blyuda-za-30-minut/"),
        ("Накипь в чайнике: чем убрать и почему она возвращается",
         SITE + "/dom-i-byt/nakip-v-chajnike/"),
    ],
}

HEAD = "**Читайте также:**"


def state_of(pub: dict) -> dict:
    cs = (pub.get("content") or {}).get("articleContent", {}).get("contentState")
    if not isinstance(cs, str):
        raise ValueError("нет contentState у публикации %s" % pub.get("id"))
    return json.loads(cs)


def make_tail(links: list[tuple[str, str]]) -> tuple[list[dict], dict]:
    """Три блока «Читайте также» в формате редактора Дзена."""
    import dzen_create_from_site as cfs

    body = HEAD + "\n" + "\n".join("- [%s](%s)" % (t, u) for t, u in links)
    sub = cfs.md_to_state(body)
    blocks = [b for b in sub["blocks"]
              if not (b.get("text") or "").startswith("Подпишитесь на канал")]
    return blocks, sub["entityMap"]


def append_blocks(state: dict, links: list[tuple[str, str]]) -> dict:
    """Возвращает новый state с дописанными блоками и сдвинутыми ключами сущностей."""
    state = json.loads(json.dumps(state))
    blocks = state.get("blocks") or []
    emap = state.get("entityMap") or {}
    if isinstance(emap, list):
        emap = {str(i): v for i, v in enumerate(emap)}
    if not isinstance(emap, dict):
        emap = {}
    base = 0
    for k in emap:
        try:
            base = max(base, int(k) + 1)
        except (TypeError, ValueError):
            pass

    tail, tail_emap = make_tail(links)
    for k, v in tail_emap.items():
        emap[str(base + int(k))] = v
    for b in tail:
        for r in b.get("entityRanges") or []:
            r["key"] = base + int(r["key"])
    state["blocks"] = blocks + tail
    state["entityMap"] = emap
    return state


def targets_with_url(t) -> dict[str, dict]:
    live = m.fetch_live_published(t)
    by_title = {x.get("title") or "": x for x in live}
    out = {}
    reg = json.loads((ROOT / "dzen-manual" / "published.json").read_text(encoding="utf-8"))
    for pubid in TARGETS:
        entry = reg.get(pubid) or {}
        title = entry.get("title") or ""
        hit = by_title.get(title) or {}
        out[pubid] = {"title": title, "url": hit.get("url") or "",
                      "live_status": hit.get("status") or ""}
    return out


def main() -> None:
    apply = "--apply" in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    t = m.tab()
    info = targets_with_url(t)
    results = []
    for pubid in TARGETS:
        if only and pubid not in only:
            continue
        print("=" * 70)
        print(pubid, info[pubid]["title"], info[pubid]["url"])
        pub, res, kind = m.get_publication(t, pubid)
        if not pub:
            print("  !! публикация не получена:", kind, res.get("status"))
            results.append((pubid, "no-pub"))
            continue
        state = state_of(pub)
        text = "\n".join(b.get("text") or "" for b in state.get("blocks") or [])
        if "Читайте также" in text:
            print("  уже есть «Читайте также» — пропуск")
            results.append((pubid, "already"))
            continue
        new_state = append_blocks(state, TARGETS[pubid])
        new_text = "\n".join(b.get("text") or "" for b in new_state["blocks"])
        assert "Читайте также" in new_text and new_text.count("Читайте также") == 1
        print("  блоков: %d -> %d; сущностей: %d -> %d" % (
            len(state.get("blocks") or []), len(new_state["blocks"]),
            len(state.get("entityMap") or {}), len(new_state["entityMap"])))
        if not apply:
            print("  dry-run OK")
            continue

        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        (BACKUP_DIR / ("readalso-%s.json" % pubid)).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")

        ac = dict(pub["content"]["articleContent"])
        ac["contentState"] = json.dumps(new_state, ensure_ascii=False)
        pub["content"]["articleContent"] = ac
        reg = json.loads((ROOT / "dzen-manual" / "published.json").read_text(encoding="utf-8"))
        tags = list((reg.get(pubid) or {}).get("tags") or [])
        body = m.build_body(pub, tags, m.load_fp(t), None)
        r = m.api(t, "POST", m.PUBLISH_PATH + "?publisherId=" + m.CHANNEL_ID, body)
        print("  POST publish:", r.get("status"), str(r.get("body"))[:300].replace("\n", " "))
        if m.is_captcha_api_response(r):
            print("  !! КАПЧА — останов")
            results.append((pubid, "captcha"))
            break
        time.sleep(4)
        pub2, _, _ = m.get_publication(t, pubid)
        state2 = state_of(pub2) if pub2 else {}
        ok = "Читайте также" in "\n".join(b.get("text") or "" for b in state2.get("blocks") or [])
        print("  проверка после: ", "OK" if ok else "НЕ НАШЕЛ «Читайте также»")
        results.append((pubid, "ok" if ok else "not-verified"))
    print("=" * 70)
    print("ИТОГ:", ", ".join("%s=%s" % x for x in results))


if __name__ == "__main__":
    main()
