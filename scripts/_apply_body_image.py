"""Restore a draft's contentState from backup, then apply a body-image variant
and verify by scanning the editor DOM for real <img> elements."""
import json
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa
import dzen_publish_api as m  # noqa
import _try_body_image as exp  # noqa

PUBID = sys.argv[1]
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "B"
COVER = sys.argv[3] if len(sys.argv) > 3 else "muzyka-plejlist.jpg"
EDITOR = ("https://dzen.ru/profile/editor/id/%s/%s/edit" % (m.CHANNEL_ID, PUBID))

IMG_SCAN = r"""(() => {
  const imgs = [...document.querySelectorAll('img')].map(i => ({
    src: (i.currentSrc || i.src || '').slice(0, 160),
    w: Math.round(i.getBoundingClientRect().width),
    h: Math.round(i.getBoundingClientRect().height)}));
  const figures = [...document.querySelectorAll('figure,[class*=image],[class*=Image]')]
    .slice(0, 20).map(e => ({tag: e.tagName.toLowerCase(), cls: (e.className||'').toString().slice(0,60),
      w: Math.round(e.getBoundingClientRect().width), h: Math.round(e.getBoundingClientRect().height)}));
  return JSON.stringify({imgs: imgs, figures: figures});
})()"""


def editor_tab():
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    pages.sort(key=lambda t: 0 if "dzen.ru/profile/editor" in (t.get("url") or "") else 9)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def scan(label, shot_name):
    t = editor_tab()
    t.bring_to_front()
    raw = t.js(IMG_SCAN)
    data = json.loads(raw)
    print("\n[%s] img elements: %d" % (label, len(data["imgs"])))
    for i in data["imgs"][:12]:
        print("   %sx%s %s" % (i["w"], i["h"], i["src"][:110]))
    big = [f for f in data["figures"] if f["w"] > 200 and f["h"] > 100]
    print("   big figure-ish elements:", len(big))
    for f in big[:6]:
        print("     ", f)
    t.shot(ROOT / "shots" / shot_name)
    return data


def main():
    t = m.tab()
    t.bring_to_front()
    m.ensure_origin(t)
    pub, _, kind = m.get_publication(t, PUBID)
    if not pub:
        raise SystemExit("нет публикации: " + kind)
    backup = json.loads((ROOT / "shots" / ("content-backup-%s.json" % PUBID)).read_text(encoding="utf-8"))

    # 1) восстановить исходное состояние
    out = exp.save_content(t, PUBID, pub, backup)
    print("restore ->", out.get("status"), str(out.get("body"))[:120])
    time.sleep(1)
    pub, _, _ = m.get_publication(t, PUBID)
    st = exp.content_state(pub)
    print("restored blocks:", len(st["blocks"]), "entities:", len(st.get("entityMap") or {}))

    # 2) загрузить картинку и вставить вариант
    cover_url = m.COVER_BASE + urllib.parse.quote(COVER)
    path = ("/editor-api/v2/add-image-from-url?publicationId=%s&url=%s&publisherId=%s"
            % (PUBID, urllib.parse.quote(cover_url, safe=""), m.CHANNEL_ID))
    up = m.api(t, "POST", path, {})
    print("upload:", up.get("status"))
    img = json.loads(up["body"])
    state = exp.build_state_variant(st, img, cover_url, VARIANT)
    out = exp.save_content(t, PUBID, pub, state)
    print("apply variant %s ->" % VARIANT, out.get("status"), str(out.get("body"))[:200])

    # 3) перезагрузить редактор и посмотреть, что отрисовалось
    tt = editor_tab()
    tt.goto(EDITOR, wait=6)
    time.sleep(2)
    scan("variant " + VARIANT, "body-image-%s.png" % VARIANT)


main()
