"""Open the publish dialog and dump its tabs/controls/inputs."""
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
print("url:", t.js("location.href"))
print("title:", t.js("document.title"))

clicked = t.js("""(() => { const b = document.querySelector('[data-testid=article-publish-btn]');
  if (!b) return 'нет кнопки'; b.click(); return 'ok'; })()""")
print("click Опубликовать:", clicked)
time.sleep(3)

DUMP = r"""(() => {
  const modal = document.querySelector('[class*=modal],[class*=Modal],[role=dialog]');
  const root = modal || document.body;
  const txt = (root.innerText || '').slice(0, 3000);
  const inputs = [...root.querySelectorAll('input,textarea')].map(i => ({
    type: i.type, name: i.name || '', placeholder: i.placeholder || '',
    value: (i.value || '').slice(0, 40), cls: (i.className||'').toString().slice(0,50)}));
  const buttons = [...root.querySelectorAll('button')].map(b => ({
    text: (b.innerText || '').trim().slice(0, 50),
    tid: b.getAttribute('data-testid') || '',
    aria: b.getAttribute('aria-label') || '',
    dis: b.disabled}));
  const tabs = [...root.querySelectorAll('[role=tab],[class*=tab],[class*=Tab]')]
    .map(e => (e.innerText || '').trim()).filter(Boolean).slice(0, 20);
  return JSON.stringify({found_modal: !!modal, text: txt, inputs, buttons, tabs});
})()"""
data = json.loads(t.js(DUMP))
print("\nmodal found:", data["found_modal"])
print("\n--- TEXT ---\n", data["text"][:2500])
print("\n--- INPUTS ---")
for i in data["inputs"]:
    print("  ", i)
print("\n--- BUTTONS ---")
for b in data["buttons"]:
    print("  ", b)
print("\n--- TABS ---")
print("  ", data["tabs"])
try:
    t.shot(ROOT / "shots" / "publish-dialog.png")
    print("\nshot: shots/publish-dialog.png")
except Exception as exc:
    print("shot failed:", exc)
