"""Search loaded JS bundles for how body images are inserted."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa


def tab():
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    pages.sort(key=lambda t: 0 if "dzen.ru/profile/editor" in (t.get("url") or "") else 9)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


t = tab()
markers = sys.argv[1:] or ["add-image-from-url"]
CTX = int(500)

JS = r"""(() => {
  const markers = %s;
  const ctx = %d;
  const set = new Set();
  [...document.querySelectorAll('script[src]')].forEach(s => set.add(s.src));
  [...document.querySelectorAll('link[rel=modulepreload],link[rel=preload][as=script]')]
    .forEach(l => set.add(l.href));
  performance.getEntriesByType('resource').forEach(e => {
    if (e.initiatorType === 'script' || /\\.js(\\?|$)/.test(e.name)) set.add(e.name);
  });
  const urls = [...set];
  window.__grepResult = {urls: urls.length, hits: []};
  const jobs = urls.map(u => fetch(u, {credentials: 'omit'}).then(r => r.ok ? r.text() : '')
    .then(txt => {
      for (const m of markers) {
        let i = -1, n = 0;
        while ((i = txt.indexOf(m, i + 1)) !== -1 && n < 4) {
          n++;
          window.__grepResult.hits.push({url: u, marker: m, at: i,
            ctx: txt.slice(Math.max(0, i - ctx), i + ctx)});
        }
      }
    }).catch(() => {}));
  return Promise.all(jobs).then(() => JSON.stringify(
    {urls: window.__grepResult.urls, hits: window.__grepResult.hits,
     scanned: urls.slice(0, 60)}));
})()""" % (json.dumps(markers), CTX)

raw = t.js(JS)
data = json.loads(raw)
print("js resources:", data["urls"], "| hits:", len(data["hits"]))
for u in data.get("scanned", [])[:30]:
    print("   ", u[:140])
Path(ROOT / "shots" / "bundle-grep.json").write_text(
    json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
for h in data["hits"][:12]:
    print("\n=== %s @ %s (%s) ===" % (h["marker"], h["at"], h["url"][-70:]))
    print(h["ctx"])
