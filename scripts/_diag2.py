"""Inventory of live Dzen drafts + articleContent structure."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa

t = m.tab()
path = ("/editor-api/v3/publications?state=draft&pageSize=100&publisherId=%s&view=list"
        % m.CHANNEL_ID)
res = m.api(t, "GET", path)
data = json.loads(res["body"])
drafts = data.get("drafts") or []
pubmap = {p.get("id"): p for p in (data.get("publications") or [])}
print("drafts:", len(drafts), "| publications in payload:", len(pubmap))
print("samples keys:", sorted(drafts[0].keys())[:40] if drafts else "-")

out = []
for d in drafts:
    did = d.get("id")
    prev = ((d.get("content") or {}).get("preview") or {})
    img = prev.get("image") or {}
    ac = (d.get("content") or {}).get("articleContent") or {}
    blocks = ac.get("blocks") or []
    out.append({"id": did, "title": (prev.get("title") or "").strip(),
                "cover": bool(img.get("id")), "status": d.get("status"),
                "keys": sorted(d.keys())[:20], "nblocks": len(blocks),
                "acKeys": sorted(ac.keys())})

print("\n=== DRAFTS ===")
for i, r in enumerate(out):
    print("%2d %s cover=%-5s status=%-10s blocks=%-3s | %s" % (
        i, r["id"], r["cover"], r["status"], r["nblocks"], r["title"][:60]))

Path(ROOT / "dzen-manual" / "drafts_probe.json").write_text(
    json.dumps(drafts, ensure_ascii=False, indent=1), encoding="utf-8")
Path(ROOT / "dzen-manual" / "drafts_probe_summary.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

if drafts:
    d = drafts[0]
    print("\n=== draft[0] full skeleton ===")
    skel = {k: (type(v).__name__ if not isinstance(v, (str, int, float, bool, type(None)))
                else v) for k, v in d.items()}
    print(json.dumps(skel, ensure_ascii=False, indent=1)[:2500])
    ac = (d.get("content") or {}).get("articleContent") or {}
    print("\narticleContent keys:", sorted(ac.keys()))
    for k, v in ac.items():
        s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
        print("  %s (%s): %s" % (k, type(v).__name__, str(s)[:400]))
