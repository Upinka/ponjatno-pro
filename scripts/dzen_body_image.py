#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Картинка в теле статьи Дзена: загрузка, вставка блока, проверка отрисовки.

Зачем: у публикаций не было ни обложки, ни картинок в тексте, из-за чего
владелец удалял материалы. Обложка — это preview.image, картинка в теле —
блок в articleContent.contentState.

Схема блока найдена живым экспериментом на черновике (см. shots/body-image-*.png):

    entityMap[N] = {"type": "IMAGE", "mutability": "IMMUTABLE",
                    "data": {"image": <объект картинки из add-image-from-url>}}
    blocks[]     = {"key": "...", "type": "atomic", "text": " ", "depth": 0,
                    "inlineStyleRanges": [],
                    "entityRanges": [{"offset": 0, "length": 1, "key": N}],
                    "data": {}}

Проверка отрисовки — только по живому DOM редактора (<img> с нашим image id),
иначе «вставилось» остаётся недоказанным.

Команды:
    python scripts/dzen_body_image.py restore <pubid>
    python scripts/dzen_body_image.py add <pubid> <cover-file> [--variant A|B|C] [--slot N]
    python scripts/dzen_body_image.py check <pubid>
"""

from __future__ import annotations

import json
import random
import string
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa: E402
import dzen_publish_api as m  # noqa: E402

SAVE_PATH = "/editor-api/v2/update-publication-content"
UPLOAD_PATH = ("/editor-api/v2/add-image-from-url?publicationId=%s&url=%s&publisherId=%s")
EDITOR = "https://dzen.ru/profile/editor/id/%s/%s/edit"
SHOTS = ROOT / "shots"
STATE_DIR = ROOT / "dzen-manual" / "content-backups"

IMG_SCAN = r"""(() => {
  const imgs = [...document.querySelectorAll('img')].map(i => ({
    src: (i.currentSrc || i.src || '').slice(0, 200),
    w: Math.round(i.getBoundingClientRect().width),
    h: Math.round(i.getBoundingClientRect().height)}));
  return JSON.stringify(imgs);
})()"""


# --- состояние ---------------------------------------------------------------
def get_state(pub) -> dict:
    ac = (pub.get("content") or {}).get("articleContent") or {}
    cs = ac.get("contentState")
    if not isinstance(cs, str):
        return {"blocks": [], "entityMap": {}}
    return json.loads(cs)


def get_image_entity_keys(state: dict) -> list[int]:
    emap = state.get("entityMap") or {}
    keys = []
    if isinstance(emap, dict):
        for k, v in emap.items():
            if str((v or {}).get("type")).upper() == "IMAGE":
                keys.append(k)
    return keys


def has_image_block(pub) -> bool:
    """Есть ли в теле настоящий блок картинки (entity IMAGE + referencing block)."""
    state = get_state(pub)
    img_keys = set(str(k) for k in get_image_entity_keys(state))
    if not img_keys:
        return False
    for b in state.get("blocks") or []:
        for r in b.get("entityRanges") or []:
            if str(r.get("key")) in img_keys:
                return True
        if str(b.get("type") or "") in ("image", "figure"):
            return True
    return False


def backup(pubid: str, state: dict) -> Path:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / ("%s.original.json" % pubid)
    if not path.exists():                       # не затираем исходник
        path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return path


# --- API ---------------------------------------------------------------------
def upload_image(t, pubid: str, cover_file: str) -> dict | None:
    url = m.COVER_BASE + urllib.parse.quote(cover_file)
    path = UPLOAD_PATH % (pubid, urllib.parse.quote(url, safe=""), m.CHANNEL_ID)
    for attempt in range(3):
        res = m.api(t, "POST", path, {})
        if res.get("status") == 200:
            try:
                return json.loads(res["body"])
            except Exception:
                pass
        m.log("загрузка картинки %s: попытка %d -> %s %s" % (
            cover_file, attempt + 1, res.get("status"), str(res.get("body"))[:160]))
        time.sleep(2 + attempt * 2)
    return None


def save_content(t, pubid: str, pub: dict, state: dict) -> dict:
    row = m.find_row(pubid) or {}
    content = dict(pub.get("content") or {})
    content["articleContent"] = {"contentState": json.dumps(state, ensure_ascii=False)}
    body = {
        "id": pubid,
        "preview": content.get("preview") or {},
        "snippetFrozen": bool((pub.get("privateData") or {}).get("snippetFrozen", False)),
        "hasNativeAds": bool(pub.get("hasNativeAds", False)),
        "commentsFlagState": pub.get("commentsFlagState") or "on",
        "delayedPublicationFlagState": "off",
        "visibleComments": pub.get("visibleComments") or "visible",
        "visibilityType": pub.get("visibilityType") or "all",
        "premiumTariffs": pub.get("premiumTariffs") or [],
        "commentsPremiumTariffs": pub.get("commentsPremiumTariffs") or [],
        "customCommentsTitle": pub.get("customCommentsTitle") or "",
        "articleContent": content["articleContent"],
        "tagsInput": {"tags": m.parse_tags(row.get("tags") or ""),
                      "detectedTagsShown": True},
        "darkPost": bool(pub.get("darkPost", False)),
        "pixelsUpdate": {"active": False, "pixels": {}},
        "fp": m.load_fp(t),
    }
    res = m.api(t, "POST", SAVE_PATH + "?publisherId=" + m.CHANNEL_ID, body)
    (SHOTS / ("save-response-%s.json" % pubid)).write_text(
        json.dumps(res, ensure_ascii=False, indent=1)[:100000], encoding="utf-8")
    return res


def _newkey() -> str:
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(16))


IMG_HOST = "https://avatars.dzeninfra.ru/get-%s/%s/%s/%s"


def image_link(img: dict, size: str) -> str:
    """Реальный CDN-адрес картинки (проверено по ленте Дзена:
    https://avatars.dzeninfra.ru/get-zen_doc/<groupId>/<imageName>/<size>)."""
    ns = img.get("namespace") or "zen_doc"
    group = img.get("groupId") or 271828
    name = img.get("imageName") or img.get("id")
    return IMG_HOST % (ns, group, name, size)


def image_block(img: dict, caption: str = "") -> dict:
    """Блок картинки в теле статьи — схема самого редактора Дзена (pC в бандле):
    {type:"image", data:{id, src, scaleWidth, scaleHeight, scaleSrc,
                         width, height, mainColor, caption, origFormat}}"""
    sizes = img.get("sizes") or {}
    main = sizes.get("scale_1200") or sizes.get("scale_2400") or next(iter(sizes.values()), {})
    scale_size = "scale_1200" if "scale_1200" in sizes else "scale_2400"
    src = image_link(img, scale_size)
    ok_size = "orig" if "orig" in sizes else "lazy_smart_crop_1280x720"
    ok = sizes.get(ok_size) or main
    return {
        "key": _newkey(),
        "text": "",
        "type": "image",
        "depth": 0,
        "inlineStyleRanges": [],
        "entityRanges": [],
        "data": {
            "id": str(random.random()),
            "src": src,
            "scaleWidth": ok.get("width") or main.get("width"),
            "scaleHeight": ok.get("height") or main.get("height"),
            "scaleSrc": image_link(img, ok_size),
            "width": main.get("width"),
            "height": main.get("height"),
            "mainColor": (img.get("meta") or {}).get("mainColor") or "#FFFFFF",
            "caption": caption,
            "origFormat": (img.get("meta") or {}).get("origFormat") or "JPEG",
        },
    }


def make_image_block(img: dict, n_entities: int, block_type: str = "atomic",
                     with_entity: bool = True) -> tuple[dict, dict | None]:
    key = _newkey()
    entity = None
    eranges = []
    if with_entity:
        entity = {"type": "IMAGE", "mutability": "IMMUTABLE", "data": {"image": img}}
        eranges = [{"offset": 0, "length": 1, "key": n_entities}]
    block = {"key": key, "text": " " if block_type == "atomic" else "", "type": block_type,
             "depth": 0, "inlineStyleRanges": [], "entityRanges": eranges, "data": {}}
    return block, entity


def insert_image(t, pubid: str, pub: dict, img: dict, position: int = 1,
                 block_type: str = "image", caption: str = "") -> dict:
    state = get_state(pub)
    blocks = state.get("blocks") or []
    if block_type == "image":
        block = image_block(img, caption)
    else:
        emap = state.get("entityMap") or {}
        if not isinstance(emap, dict):
            emap = {}
        n = max([int(k) for k in emap] or [-1]) + 1
        block, entity = make_image_block(img, n, "atomic")
        state["entityMap"] = dict(emap, **{str(n): entity})
    blocks.insert(max(0, min(position, len(blocks))), block)
    state["blocks"] = blocks
    return state


def verify_rendered(pubid: str, image_id: str, wait: float = 6.0,
                    shot_name: str | None = None) -> dict:
    """Открывает редактор и ищет <img> с нашим image id в живом DOM."""
    pages = [x for x in cdp.tabs() if x.get("type") == "page"]
    pages.sort(key=lambda x: 0 if "dzen.ru/profile/editor" in (x.get("url") or "") else 9)
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    t.goto(EDITOR % (m.CHANNEL_ID, pubid), wait=wait)
    time.sleep(2)
    imgs = json.loads(t.js(IMG_SCAN) or "[]")
    hit = [i for i in imgs if image_id in (i.get("src") or "")]
    visible = [i for i in hit if i.get("w", 0) >= 200 and i.get("h", 0) >= 100]
    if shot_name:
        try:
            t.shot(SHOTS / shot_name)
        except Exception as exc:
            m.log("скриншот не снят: %s" % exc)
    return {"tab": t, "imgs_total": len(imgs), "hit": hit, "visible": visible,
            "rendered": bool(visible)}


# --- команды -----------------------------------------------------------------
def cmd_check(pubid: str) -> dict:
    t = m.tab()
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        print("нет публикации:", kind)
        return {"ok": False}
    state = get_state(pub)
    img_keys = get_image_entity_keys(state)
    atomic = [b for b in state["blocks"] if (b.get("type") or "") in ("atomic", "image", "figure")]
    out = {"blocks": len(state["blocks"]), "image_entities": len(img_keys),
           "atomic_blocks": len(atomic), "has_image_block": has_image_block(pub)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def cmd_restore(pubid: str) -> None:
    path = STATE_DIR / ("%s.original.json" % pubid)
    if not path.exists():
        raise SystemExit("нет резервной копии: %s" % path)
    state = json.loads(path.read_text(encoding="utf-8"))
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        raise SystemExit("нет публикации: " + kind)
    backup(pubid, get_state(pub))
    res = save_content(t, pubid, pub, state)
    print("restore ->", res.get("status"), str(res.get("body"))[:200])
    print("blocks:", len(state["blocks"]))


def cmd_add(pubid: str, cover_file: str, block_type: str = "atomic",
            position: int = 1) -> None:
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        raise SystemExit("нет публикации: " + kind)
    state = get_state(pub)
    backup(pubid, state)
    print("было: blocks=%d entities=%d" % (len(state["blocks"]), len(state.get("entityMap") or {})))
    if has_image_block(pub):
        print("в теле уже есть картинка — вставлять не нужно")
        return

    img = upload_image(t, pubid, cover_file)
    if not img:
        raise SystemExit("картинка не загрузилась")
    print("загружено: id=%s" % img.get("id"))

    new_state = insert_image(t, pubid, pub, img, position=position, block_type=block_type)
    res = save_content(t, pubid, pub, new_state)
    print("сохранение ->", res.get("status"), str(res.get("body"))[:200])
    if res.get("status") != 200:
        raise SystemExit("сервер не принял контент")

    time.sleep(1)
    pub2, _, _ = m.get_publication(t, pubid)
    st2 = get_state(pub2)
    print("стало: blocks=%d entities=%d" % (len(st2["blocks"]), len(st2.get("entityMap") or {})))

    v = verify_rendered(pubid, img.get("id", ""),
                        shot_name="body-image-%s.png" % pubid)
    print("DOM: imgs=%d hits=%d visible=%d rendered=%s" % (
        v["imgs_total"], len(v["hit"]), len(v["visible"]), v["rendered"]))
    for i in v["hit"][:5]:
        print("   ", i)
    if not v["rendered"]:
        print("ВНИМАНИЕ: блок сохранён, но в редакторе не отрисовался")


def cmd_strip(pubid: str) -> None:
    """Убирает все блоки-картинки (entity IMAGE) и возвращает черновик к тексту."""
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    pub, _, kind = m.get_publication(t, pubid)
    if not pub:
        raise SystemExit("нет публикации: " + kind)
    state = get_state(pub)
    emap = state.get("entityMap") or {}
    if not isinstance(emap, dict):
        emap = {}
    img_keys = set(str(k) for k in get_image_entity_keys(state))
    blocks = []
    removed = 0
    for b in state.get("blocks") or []:
        refs = {str(r.get("key")) for r in (b.get("entityRanges") or [])}
        if str(b.get("type") or "") in ("image", "figure") or (refs & img_keys):
            removed += 1
            continue
        blocks.append(b)
    state["blocks"] = blocks
    state["entityMap"] = {k: v for k, v in emap.items() if str(k) not in img_keys}
    res = save_content(t, pubid, pub, state)
    print("strip -> %s | блоков удалено: %d | осталось blocks=%d entities=%d" % (
        res.get("status"), removed, len(blocks), len(state["entityMap"])))


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0]
    if cmd == "check":
        cmd_check(args[1])
    elif cmd == "strip":
        cmd_strip(args[1])
    elif cmd == "restore":
        cmd_restore(args[1])
    elif cmd == "add":
        block_type = "image"
        position = 1
        if "--variant" in args:
            block_type = "image" if args[args.index("--variant") + 1].upper() == "B" else "atomic"
        if "--slot" in args:
            position = int(args[args.index("--slot") + 1])
        cmd_add(args[1], args[2], block_type, position)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
