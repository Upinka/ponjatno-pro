"""Focus the body, hover the gutter, look for the block-insert (+) control."""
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


def click(x, y):
    for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
        t.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
        time.sleep(0.12)


# клик по абзацу, чтобы поставить каретку
click(500, 320)
time.sleep(1)
print("active element:", t.js("(document.activeElement||{}).className || 'none'"))
print("selection:", t.js("String(window.getSelection ? window.getSelection().toString().slice(0,40) : '')"))

# наведение в левое поле того же абзаца
for x in (175, 165, 155, 300):
    t.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=320)
    time.sleep(0.35)
time.sleep(1.0)

SCAN = r"""(() => {
  const out = [];
  [...document.querySelectorAll('div,span,button,[role=button],svg')].forEach(e => {
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (r.left < 100 || r.left > 300 || r.width > 140 || r.height > 140) return;
    if (r.top < 200 || r.top > 900) return;
    out.push({tag: e.tagName.toLowerCase(), x: Math.round(r.x), y: Math.round(r.y),
      w: Math.round(r.width), h: Math.round(r.height),
      cls: (e.className || '').toString().slice(0, 60),
      aria: e.getAttribute('aria-label') || '', testid: e.getAttribute('data-testid') || '',
      txt: ((e.innerText || '').trim()).slice(0, 24)});
  });
  return JSON.stringify(out.slice(0, 40));
})()"""
for it in json.loads(t.js(SCAN)):
    print("  %-6s x=%-4s y=%-4s %sx%s aria=%-16s tid=%-16s %s" % (
        it["tag"], it["x"], it["y"], it["w"], it["h"], it["aria"][:16],
        it["testid"][:16], it["cls"][:48]))
t.shot(ROOT / "shots" / "editor-focus-hover.png")
print("shot ok")
