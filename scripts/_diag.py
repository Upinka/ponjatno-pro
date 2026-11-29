"""Diagnose: healthy published item structure, drafts enumeration, covers on disk."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa


def show(pubid, label):
    t = m.tab()
    pub, res, kind = m.get_publication(t, pubid)
    print("\n--- %s %s kind=%s status=%s" % (label, pubid, kind, m.pub_status(pub)))
    if not pub:
        print("   body:", str(res.get("body"))[:200])
        return
    content = pub.get("content") or {}
    prev = content.get("preview") or {}
    print("   title:", (prev.get("title") or "")[:70])
    print("   preview.keys:", sorted(prev.keys()))
    print("   preview.image:", json.dumps(prev.get("image"), ensure_ascii=False)[:300])
    ac = content.get("articleContent") or {}
    blocks = ac.get("blocks") or []
    print("   blocks:", len(blocks))
    for b in blocks[:6]:
        s = json.dumps(b, ensure_ascii=False)
        print("     -", (b.get("type") or b.get("blockType")), s[:160])
    imgs = [b for b in blocks if "image" in json.dumps(b, ensure_ascii=False).lower()]
    print("   IMAGE-ish blocks:", len(imgs))
    for b in imgs[:3]:
        print("     *", json.dumps(b, ensure_ascii=False)[:400])
    Path(ROOT / "shots" / ("diag-%s.json" % pubid)).write_text(
        json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")


# a healthy earlier publication
show("6b0b8c27e4adc5391a0b851c", "HEALTHY")
show("6b095eee34e0bf79e48e4897", "DELETED-ONE")

print("\n=== DRAFTS enumeration attempts ===")
t = m.tab()
for q in ["state=draft&pageSize=100&publisherId=%s&view=list",
          "state=drafts&pageSize=100&publisherId=%s&view=list",
          "state=all&pageSize=100&publisherId=%s&view=list",
          "state=draft&pageSize=100&publisherId=%s",
          "state=draft&pageSize=20&publisherId=%s&view=list&page=1"]:
    path = "/editor-api/v3/publications?" + (q % m.CHANNEL_ID)
    res = m.api(t, "GET", path)
    body = str(res.get("body"))[:120]
    n = "?"
    try:
        data = json.loads(res.get("body") or "{}")
        n = len(data.get("publications") or [])
        keys = sorted(data.keys())
    except Exception:
        keys = []
    print("  %-70s -> %s n=%s keys=%s %s" % (q % m.CHANNEL_ID, res.get("status"), n, keys, body if n in (0, "?") else ""))

print("\n=== drafts.json shape ===")
d = json.loads((ROOT / "dzen-manual" / "drafts.json").read_text(encoding="utf-8"))
print("type:", type(d).__name__, "len:", len(d))
if isinstance(d, dict):
    k = list(d)[0]
    print("first key:", k)
    v = d[k]
    print("first value keys:", sorted(v.keys()) if isinstance(v, dict) else type(v))
    print("sample:", json.dumps(v, ensure_ascii=False)[:600])

print("\n=== static/covers vs queue ===")
covers = {p.name for p in m.COVERS.iterdir()}
q = json.loads((ROOT / "dzen-manual" / "queue.json").read_text(encoding="utf-8"))
print("covers on disk:", len(covers))
for row in q:
    c = row.get("cover") or ""
    print("  %-6s %-55s exists=%s" % (row.get("pubid")[:6], c, c in covers))
