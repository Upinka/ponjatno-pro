"""Open the editor actions dropdown and dump its items."""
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
print("click ...:", t.js("(() => { const b = document.querySelector("
                         "'[data-testid=editor-publication-actions-dropdown]');"
                         " if (!b) return 'нет'; b.click(); return 'ok'; })()"))
time.sleep(1.2)

MENU = r"""(() => {
  const items = [];
  [...document.querySelectorAll('div,button,a,li,[role=menuitem]')].forEach(e => {
    const r = e.getBoundingClientRect();
    const txt = ((e.innerText || '').trim());
    if (r.width === 0 || r.height === 0 || !txt || txt.length > 60) return;
    if (txt.includes('\n')) return;
    items.push({txt: txt, x: Math.round(r.x), y: Math.round(r.y),
                tag: e.tagName.toLowerCase(), tid: e.getAttribute('data-testid') || '',
                cls: (e.className || '').toString().slice(0, 50)});
  });
  return JSON.stringify(items.slice(0, 60));
})()"""
items = json.loads(t.js(MENU))
print("\n=== VISIBLE TEXT ITEMS (%d) ===" % len(items))
seen = set()
for it in items:
    k = (it["txt"], it["y"])
    if k in seen:
        continue
    seen.add(k)
    print("  %-6s x=%-4s y=%-4s tid=%-28s %s" % (it["tag"], it["x"], it["y"], it["tid"][:28], it["txt"][:50]))
t.shot(ROOT / "shots" / "editor-actions-menu.png")
print("\nshot: shots/editor-actions-menu.png")
