"""Upload a cover and discover the working CDN link for the uploaded image."""
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import dzen_publish_api as m  # noqa

PUBID = sys.argv[1]
COVER = sys.argv[2]

t = m.tab()
t.bring_to_front()
m.ensure_origin(t)

cover_url = m.COVER_BASE + urllib.parse.quote(COVER)
path = ("/editor-api/v2/add-image-from-url?publicationId=%s&url=%s&publisherId=%s"
        % (PUBID, urllib.parse.quote(cover_url, safe=""), m.CHANNEL_ID))
res = m.api(t, "POST", path, {})
print("upload:", res.get("status"))
img = json.loads(res["body"])
print(json.dumps(img, ensure_ascii=False, indent=1)[:1200])

iid = img.get("id")
iname = img.get("imageName")
ns = img.get("namespace") or "zen_doc"
cands = [
    "https://avatars.mds.yandex.net/get-zen_doc/%s/scale_1200" % iid,
    "https://avatars.mds.yandex.net/get-%s/%s/scale_1200" % (ns, iname),
    "https://avatars.mds.yandex.net/get-%s/%s/scale_1200" % (ns, iid),
    "https://avatars.mds.yandex.net/get-zen_doc/%s/orig" % iname,
]
CHECK = """(async () => { const out = [];
  for (const u of %s) {
    try { const r = await fetch(u, {method: 'GET'});
      const ct = r.headers.get('content-type') || '';
      out.push({url: u, status: r.status, type: ct, len: (await r.blob()).size});
    } catch (e) { out.push({url: u, error: String(e)}); }
  }
  return JSON.stringify(out); })()""" % json.dumps(cands)
res2 = t.js(CHECK)
for row in json.loads(res2):
    print("  %-100s %s" % (row["url"][:100], {k: v for k, v in row.items() if k != "url"}))
Path(ROOT / "shots" / ("image-object-%s.json" % PUBID)).write_text(
    json.dumps(img, ensure_ascii=False, indent=1), encoding="utf-8")
