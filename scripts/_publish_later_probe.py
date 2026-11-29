"""Tick «Опубликовать позже» in the publish dialog and dump the date/time controls."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa

PUBID = sys.argv[1] if len(sys.argv) > 1 else "6b095eeb2680b012bd2d1012"
CHANNEL = "6b03b148397a0d2ee6fd26d9"
EDITOR = "https://dzen.ru/profile/editor/id/%s/%s/edit" % (CHANNEL, PUBID)

pages = [t for t in cdp.tabs() if t.get("type") == "page"]
pages.sort(key=lambda t: 0 if "dzen.ru" in (t.get("url") or "") else 9)
t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
t.bring_to_front()
t.goto(EDITOR, wait=7)
t.js("(() => { const b = document.querySelector('[data-testid=article-publish-btn]');"
     " if (b) b.click(); return 1; })()")
time.sleep(2.5)

DUMP = r"""(() => {
  const root = [...document.querySelectorAll('[class*=modal],[class*=Modal],[role=dialog]')]
    .filter(e => e.getBoundingClientRect().height > 300)[0] || document.body;
  const inputs = [...root.querySelectorAll('input,textarea,select,[role=switch],[role=checkbox]')]
    .map(i => ({tag: i.tagName.toLowerCase(), type: i.type || '',
      role: i.getAttribute('role') || '', ph: i.placeholder || '',
      val: (i.value || '').slice(0, 40), aria: i.getAttribute('aria-label') || '',
      tid: i.getAttribute('data-testid') || '',
      cls: (i.className || '').toString().slice(0, 50),
      vis: i.getBoundingClientRect().height > 0}));
  return JSON.stringify({text: (root.innerText || '').slice(0, 1200), inputs});
})()"""

print("=== BEFORE tick ===")
d = json.loads(t.js(DUMP) or "{}")
print([i for i in d.get("inputs", []) if i.get("vis")])

TICK = r"""(() => {
  const boxes = [...document.querySelectorAll('input[type=checkbox]')];
  const withLabel = boxes.map(b => ({
    b, lbl: ((b.closest('label') || b.parentElement || {}).innerText || '').trim().slice(0, 60)}));
  const target = withLabel.find(x => /позже/i.test(x.lbl)) || withLabel[0];
  if (!target) return 'нет чекбокса';
  target.b.click();
  return 'нажат: ' + target.lbl;
})()"""
print("\ntick:", t.js(TICK))
time.sleep(2)

print("\n=== AFTER tick ===")
d = json.loads(t.js(DUMP) or "{}")
print("TEXT:", d.get("text", "")[:900])
print("\nINPUTS:")
for i in d.get("inputs", []):
    print("  ", json.dumps(i, ensure_ascii=False)[:200])
t.shot(ROOT / "shots" / "publish-later-ticked.png")
print("\nshot: shots/publish-later-ticked.png")
