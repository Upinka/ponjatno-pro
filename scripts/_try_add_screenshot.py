"""Experiment: does /editor-api/v2/add-screenshot insert a body image?"""
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa

PUBID = sys.argv[1] if len(sys.argv) > 1 else "6b095eeb2680b012bd2d1012"
IMG = sys.argv[2] if len(sys.argv) > 2 else "https://ponjatno-pro.ru/static/covers/muzyka-plejlist.jpg"

t = m.tab()
t.bring_to_front()
m.ensure_origin(t)

pub, _, kind = m.get_publication(t, PUBID)
print("before: kind=%s status=%s" % (kind, m.pub_status(pub)))
cs = (((pub or {}).get("content") or {}).get("articleContent") or {}).get("contentState")
before_blocks = len(json.loads(cs)["blocks"]) if cs else 0
before_ent = len(json.loads(cs).get("entityMap") or {}) if cs else 0
print("before blocks=%d entities=%d" % (before_blocks, before_ent))

path = "/editor-api/v2/add-screenshot?publicationId=%s&url=%s&useMobileScreen=false" % (
    PUBID, urllib.parse.quote(IMG, safe=""))
res = m.api(t, "POST", path, {})
print("\nadd-screenshot -> status", res.get("status"))
print("body:", str(res.get("body"))[:600])

pub2, _, kind2 = m.get_publication(t, PUBID)
cs2 = (((pub2 or {}).get("content") or {}).get("articleContent") or {}).get("contentState")
if cs2:
    st = json.loads(cs2)
    print("after blocks=%d entities=%d" % (len(st["blocks"]), len(st.get("entityMap") or {})))
    if len(st["blocks"]) != before_blocks:
        print("\nCHANGED! entityMap:", json.dumps(st.get("entityMap"), ensure_ascii=False)[:1200])
        for b in st["blocks"]:
            if (b.get("type") or "") not in ("unstyled",):
                print("block:", json.dumps(b, ensure_ascii=False)[:600])
    else:
        print("body blocks unchanged")
