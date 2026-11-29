"""Read-only live probe of the Dzen studio via editor API."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa
import dzen_publish_api as m  # noqa


def main() -> None:
    t = m.tab()
    print("tab:", m.tab_url(t))
    print("\n=== LIVE PUBLISHED (v3) ===")
    live = m.fetch_live_published(t)
    print("count:", len(live))
    for it in live:
        pt = it.get("publishTime") or ""
        if isinstance(pt, (int, float)):
            import datetime as _dt
            pt = _dt.datetime.fromtimestamp(pt / 1000, m.MSK).strftime("%Y-%m-%d %H:%M МСК")
        print("  %s | %s | %s | %s" % (it.get("pubid"), pt, it.get("status"),
                                      (it.get("title") or "")[:60]))
        print("     ", it.get("url"))

    print("\n=== DRAFTS (state=draft) ===")
    path = ("/editor-api/v3/publications?state=draft&pageSize=100&publisherId=%s&view=list"
            % m.CHANNEL_ID)
    res = m.api(t, "GET", path)
    print("status:", res.get("status"))
    drafts = []
    if res.get("status") == 200:
        data = json.loads(res["body"])
        drafts = data.get("publications") or []
        print("count:", len(drafts), "total:", data.get("total"))
        for p in drafts:
            prev = ((p.get("content") or {}).get("preview") or {})
            img = prev.get("image") or {}
            print("  %s cov=%s pub=%s | %s" % (
                p.get("id"), (img.get("id") or "NONE")[:12], p.get("status"),
                (prev.get("title") or "")[:60]))
    Path(ROOT / "dzen-manual" / "drafts_raw_probe.json").write_text(
        json.dumps(drafts, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n=== CHECK published candidate 6b095eee34e0bf79e48e4897 ===")
    pub, r, kind = m.get_publication(t, "6b095eee34e0bf79e48e4897")
    print("kind:", kind, "status:", m.pub_status(pub))
    if pub:
        prev = ((pub.get("content") or {}).get("preview") or {})
        print("preview keys:", sorted(prev.keys()))
        print("preview.image:", json.dumps(prev.get("image"), ensure_ascii=False)[:400])
        ac = (pub.get("content") or {}).get("articleContent") or {}
        blocks = ac.get("blocks") or []
        print("blocks:", len(blocks),
              "types:", [(b.get("type") or b.get("blockType")) for b in blocks][:30])
        n_img = sum(1 for b in blocks if "image" in json.dumps(b)[:2000].lower())
        print("blocks mentioning image:", n_img)
        print("privateData:", json.dumps(pub.get("privateData") or {}, ensure_ascii=False)[:600])
        Path(ROOT / "shots" / "pub-6b095eee34e0bf79e48e4897.json").write_text(
            json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")


main()
