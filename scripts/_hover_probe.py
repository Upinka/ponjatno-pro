"""Find the editor's block-insert controls by hovering the article body."""
import json
import sys
import time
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
t.bring_to_front()
print("url:", t.js("location.href"))

# закрыть онбординг-баннер, если мешает
print("close banner:", t.js("(() => { const b = document.querySelector('[data-testid=close-banner]');"
                            " if (!b) return 'нет'; b.click(); return 'ok'; })()"))
time.sleep(1)

# навести мышь внутрь тела статьи
for y in (300, 340, 400):
    t.call("Input.dispatchMouseEvent", type="mouseMoved", x=300, y=y)
    time.sleep(0.4)
time.sleep(0.6)

SCAN = r"""(() => {
  const out = [];
  [...document.querySelectorAll('div,span,button,[role=button]')].forEach(e => {
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (r.left > 200 || r.width > 90 || r.height > 90) return;
    out.push({tag: e.tagName.toLowerCase(), x: Math.round(r.x), y: Math.round(r.y),
      w: Math.round(r.width), h: Math.round(r.height),
      cls: (e.className || '').toString().slice(0, 70),
      aria: e.getAttribute('aria-label') || '', title: e.getAttribute('title') || '',
      txt: ((e.innerText || '').trim()).slice(0, 30),
      testid: e.getAttribute('data-testid') || '',
      svg: !!e.querySelector('svg')});
  });
  return JSON.stringify(out);
})()"""
raw = t.js(SCAN)
items = json.loads(raw)
print("\n=== LEFT-GUTTER CANDIDATES (%d) ===" % len(items))
for it in items:
    print("  %-6s x=%-4s y=%-5s %sx%s aria=%-18s tid=%-20s cls=%s" % (
        it["tag"], it["x"], it["y"], it["w"], it["h"], it["aria"][:18],
        it["testid"][:20], it["cls"][:55]))

t.shot(ROOT / "shots" / "editor-hover.png")
print("shot: shots/editor-hover.png")
