"""Scan every live publication's contentState for image/atomic block schema."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa

t = m.tab()
live = m.fetch_live_published(t)
found = []
for it in live:
    pubid = it.get("pubid")
    pub, res, kind = m.get_publication(t, pubid)
    if not pub:
        print("%s  MISSING (%s)" % (pubid, kind))
        continue
    ac = (pub.get("content") or {}).get("articleContent") or {}
    cs = ac.get("contentState")
    if not isinstance(cs, str):
        print("%s  no contentState" % pubid)
        continue
    try:
        state = json.loads(cs)
    except Exception as exc:
        print("%s  contentState parse error %s" % (pubid, exc))
        continue
    blocks = state.get("blocks") or []
    emap = state.get("entityMap") or {}
    types = []
    if isinstance(emap, dict):
        for k, v in emap.items():
            types.append((v or {}).get("type"))
    elif isinstance(emap, list):
        for v in emap:
            types.append((v or {}).get("type"))
    atomics = [b for b in blocks if (b.get("type") or "") == "atomic"]
    imgs = [b for b in blocks if b.get("entityRanges")]
    etypes = sorted({str(x) for x in types})
    print("%s %-58s blocks=%-4d entities=%-3d etypes=%s atomic=%d withEntity=%d" % (
        pubid, (it.get("title") or "")[:58], len(blocks), len(types), etypes,
        len(atomics), len(imgs)))
    if etypes or atomics:
        found.append((pubid, state))
    Path(ROOT / "shots" / ("state-%s.json" % pubid)).write_text(
        json.dumps(state, ensure_ascii=False), encoding="utf-8")

print("\npublications with entities/atomics:", [f[0] for f in found])
if found:
    pubid, state = found[0]
    print("\n=== example from", pubid, "===")
    emap = state.get("entityMap")
    print("entityMap:", json.dumps(emap, ensure_ascii=False)[:2000])
    for b in state["blocks"]:
        if (b.get("type") or "") == "atomic" or b.get("entityRanges"):
            print("block:", json.dumps(b, ensure_ascii=False)[:800])
