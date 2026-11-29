"""Experiment: insert an image block into a draft's articleContent via
/editor-api/v2/update-publication-content and see whether the server keeps it
(and how it normalizes it).

Usage:
    python scripts/_try_body_image.py <pubid> <cover-file> [variant]

Always writes a backup of the original contentState to shots/ before touching
anything, and prints the exact server response so the result is verifiable.
"""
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

import dzen_publish_api as m  # noqa

SAVE_PATH = "/editor-api/v2/update-publication-content"


def newkey() -> str:
    abc = string.ascii_letters + string.digits
    return "".join(random.choice(abc) for _ in range(16))


def content_state(pub) -> dict:
    ac = ((pub.get("content") or {}).get("articleContent") or {})
    cs = ac.get("contentState")
    return json.loads(cs) if isinstance(cs, str) else {"blocks": [], "entityMap": {}}


def save_content(t, pubid, pub, state) -> dict:
    fp = m.load_fp(t)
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
        "tagsInput": {"tags": m.parse_tags(m.find_row(pubid).get("tags") or "")
                      if m.find_row(pubid) else [], "detectedTagsShown": True},
        "darkPost": bool(pub.get("darkPost", False)),
        "pixelsUpdate": {"active": False, "pixels": {}},
        "fp": fp,
    }
    res = m.api(t, "POST", SAVE_PATH + "?publisherId=" + m.CHANNEL_ID, body)
    (ROOT / "shots" / ("save-response-%s.json" % pubid)).write_text(
        json.dumps(res, ensure_ascii=False, indent=1)[:100000], encoding="utf-8")
    return res


def build_state_variant(base: dict, img: dict, cover_url: str, variant: str) -> dict:
    state = json.loads(json.dumps(base))
    blocks = state["blocks"]
    key = newkey()
    ent_key = str(len(state.get("entityMap") or {}))
    idx = min(1, len(blocks))          # после первого блока
    if variant == "A":                 # Draft.js-классика: atomic + IMAGE {image, src}
        entity = {"type": "IMAGE", "mutability": "IMMUTABLE",
                  "data": {"image": img, "src": cover_url}}
        block = {"key": key, "text": " ", "type": "atomic", "depth": 0,
                 "inlineStyleRanges": [], "entityRanges": [{"offset": 0, "length": 1, "key": int(ent_key)}],
                 "data": {}}
    elif variant == "B":               # блок-тип image, сущность IMAGE
        entity = {"type": "IMAGE", "mutability": "IMMUTABLE",
                  "data": {"image": img, "src": cover_url}}
        block = {"key": key, "text": "", "type": "image", "depth": 0,
                 "inlineStyleRanges": [], "entityRanges": [],
                 "data": {"image": img, "src": cover_url}}
    elif variant == "C":               # atomic + IMAGE {url}
        entity = {"type": "IMAGE", "mutability": "IMMUTABLE", "data": {"url": cover_url}}
        block = {"key": key, "text": " ", "type": "atomic", "depth": 0,
                 "inlineStyleRanges": [], "entityRanges": [{"offset": 0, "length": 1, "key": int(ent_key)}],
                 "data": {}}
    else:
        raise SystemExit("вариант A|B|C")
    blocks.insert(idx, block)
    emap = state.get("entityMap") or {}
    if not isinstance(emap, dict):
        emap = {}
    emap[ent_key] = entity
    state["entityMap"] = emap
    return state


def main() -> None:
    pubid = sys.argv[1]
    cover_file = sys.argv[2]
    variant = sys.argv[3] if len(sys.argv) > 3 else "A"

    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)

    pub, res, kind = m.get_publication(t, pubid)
    if not pub:
        raise SystemExit("нет публикации: %s %s" % (kind, str(res.get("body"))[:200]))
    base = content_state(pub)
    backup = ROOT / "shots" / ("content-backup-%s.json" % pubid)
    backup.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    print("backup:", backup, "blocks:", len(base["blocks"]))

    # 1) загрузить картинку в хранилище Дзена — ровно как делает редактор
    cover_url = m.COVER_BASE + urllib.parse.quote(cover_file)
    path = ("/editor-api/v2/add-image-from-url?publicationId=%s&url=%s&publisherId=%s"
            % (pubid, urllib.parse.quote(cover_url, safe=""), m.CHANNEL_ID))
    up = m.api(t, "POST", path, {})
    print("upload status:", up.get("status"))
    if up.get("status") != 200:
        raise SystemExit("upload failed: " + str(up.get("body"))[:300])
    img = json.loads(up["body"])
    print("image id:", img.get("id"), "sizes:", len(img.get("sizes") or {}))

    # 2) вставить блок и сохранить
    state = build_state_variant(base, img, cover_url, variant)
    print("variant %s: blocks %d -> %d" % (variant, len(base["blocks"]), len(state["blocks"])))
    out = save_content(t, pubid, pub, state)
    print("save status:", out.get("status"))
    print("save body:", str(out.get("body"))[:500])

    time.sleep(2)
    pub2, _, _ = m.get_publication(t, pubid)
    st2 = content_state(pub2)
    print("after: blocks=%d entities=%d" % (len(st2["blocks"]), len(st2.get("entityMap") or {})))
    for b in st2["blocks"][:4]:
        print("  block:", json.dumps(b, ensure_ascii=False)[:300])
    em = st2.get("entityMap") or {}
    if em:
        print("  entityMap:", json.dumps(em, ensure_ascii=False)[:500])


main()
