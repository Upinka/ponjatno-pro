"""Inspect the Dzen editor DOM: controls, contenteditable areas, block handles."""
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
print("url:", t.js("location.href"))

JS = r"""(() => {
  const out = {buttons: [], editables: [], testids: [], handles: []};
  const desc = (e) => ({
    tag: e.tagName.toLowerCase(),
    text: ((e.innerText || e.textContent || '').trim()).slice(0, 60),
    aria: e.getAttribute('aria-label') || '',
    title: e.getAttribute('title') || '',
    cls: (e.className || '').toString().slice(0, 80),
    testid: e.getAttribute('data-testid') || '',
    r: (() => { const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; })()
  });
  [...document.querySelectorAll('button,[role=button]')].filter(e => e.getBoundingClientRect().width > 0)
    .forEach(e => out.buttons.push(desc(e)));
  [...document.querySelectorAll('[contenteditable=true]')]
    .forEach(e => out.editables.push(desc(e)));
  [...document.querySelectorAll('[data-testid]')].slice(0, 80)
    .forEach(e => out.testids.push(desc(e).testid + ' @ ' + JSON.stringify(desc(e).r)));
  [...document.querySelectorAll('[class*=handle],[class*=plus],[class*=add-block],[class*=Add]')].slice(0, 40)
    .forEach(e => out.handles.push(desc(e)));
  return JSON.stringify(out);
})()"""

raw = t.js(JS)
data = json.loads(raw)
print("\n=== BUTTONS (%d) ===" % len(data["buttons"]))
for b in data["buttons"][:40]:
    print("  %-6s %-40s aria=%-22s y=%s" % (b["tag"], b["text"][:40].replace("\n", " "),
                                            b["aria"][:22], b["r"][1]))
print("\n=== CONTENTEDITABLE (%d) ===" % len(data["editables"]))
for e in data["editables"]:
    print("  ", json.dumps(e, ensure_ascii=False)[:220])
print("\n=== TESTIDS (%d) ===" % len(data["testids"]))
for x in data["testids"][:40]:
    print("  ", x)
print("\n=== HANDLES (%d) ===" % len(data["handles"]))
for h in data["handles"][:15]:
    print("  ", json.dumps(h, ensure_ascii=False)[:180])
