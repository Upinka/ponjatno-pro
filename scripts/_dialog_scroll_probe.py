"""Scroll the publish dialog and dump every field/control at each scroll step."""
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

OPEN = """(() => { const b = document.querySelector('[data-testid=article-publish-btn]');
  if (!b) return 'нет кнопки'; b.click(); return 'ok'; })()"""
print("open dialog:", t.js(OPEN))
time.sleep(2.5)

# найти прокручиваемый контейнер внутри модалки
FIND_SCROLLER = r"""(() => {
  const cands = [...document.querySelectorAll('div')].filter(e => {
    const s = getComputedStyle(e);
    return (s.overflowY === 'auto' || s.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 40
      && e.clientHeight > 200;
  });
  cands.sort((a, b) => b.clientHeight * b.scrollHeight - a.clientHeight * a.scrollHeight);
  if (!cands.length) return 'нет';
  window.__scroller = cands[0];
  return JSON.stringify({h: cands[0].clientHeight, sh: cands[0].scrollHeight,
    cls: (cands[0].className || '').toString().slice(0, 60)});
})()"""
print("scroller:", t.js(FIND_SCROLLER))

DUMP = r"""(() => {
  const root = document.querySelector('[role=dialog]') ||
    [...document.querySelectorAll('[class*=modal],[class*=Modal]')]
      .filter(e => e.getBoundingClientRect().height > 300)[0];
  if (!root) return JSON.stringify({err: 'нет модалки'});
  const inputs = [...root.querySelectorAll('input,textarea,select,[role=combobox],[role=switch],[role=checkbox]')]
    .map(i => ({tag: i.tagName.toLowerCase(), type: i.type || '', role: i.getAttribute('role') || '',
      name: i.name || '', ph: i.placeholder || '', val: (i.value || '').slice(0, 40),
      aria: i.getAttribute('aria-label') || '', cls: (i.className || '').toString().slice(0, 44),
      vis: i.getBoundingClientRect().height > 0}));
  const buttons = [...root.querySelectorAll('button')].map(b => ({
    text: (b.innerText || '').trim().slice(0, 44),
    tid: b.getAttribute('data-testid') || '', vis: b.getBoundingClientRect().height > 0}));
  return JSON.stringify({text: (root.innerText || '').slice(0, 2200), inputs, buttons});
})()"""

for step, top in enumerate([0, 400, 800, 1200, 1600]):
    t.js("(() => { if (window.__scroller) window.__scroller.scrollTop = %d; return 1; })()" % top)
    time.sleep(0.7)
    data = json.loads(t.js(DUMP) or "{}")
    print("\n===== scrollTop %d =====" % top)
    print(data.get("text", "")[:1400])
    print("-- inputs (visible) --")
    for i in data.get("inputs", []):
        if i.get("vis"):
            print("   ", json.dumps(i, ensure_ascii=False)[:190])
    t.shot(ROOT / "shots" / ("publish-dialog-%d.png" % top))
print("\nshots: publish-dialog-{0,400,800,1200,1600}.png")
