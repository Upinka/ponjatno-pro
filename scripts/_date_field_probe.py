"""Inspect the delayed-publish date control: attributes, picker, how to set it."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa
import dzen_capture_schedule as sch  # noqa

PUBID = sys.argv[1] if len(sys.argv) > 1 else "6b095eeb2680b012bd2d1012"

t = sch.tab()
t.bring_to_front()
t.goto(sch.EDITOR % (sch.CHANNEL, PUBID), wait=7)
t.js("(() => { const b = document.querySelector('[data-testid=article-publish-btn]');"
     " if (b) b.click(); return 1; })()")
time.sleep(2.5)
t.js(sch.FIND_DIALOG)
print("tick:", t.js(sch.TICK_LATER))
time.sleep(1.2)

INFO = r"""(() => {
  const root = window.__dlg || document.body;
  const t = [...root.ownerDocument.querySelectorAll('input[type=text]')];
  const date = t[0], time_ = t[1];
  const attrs = (i) => i ? {readOnly: i.readOnly, disabled: i.disabled, maxLength: i.maxLength,
      inputMode: i.inputMode, pattern: i.pattern || '', cls: (i.className||'').slice(0,60),
      parentCls: ((i.parentElement||{}).className||'').toString().slice(0,60),
      value: i.value} : null;
  const btns = [...document.querySelectorAll('button')]
    .filter(b => (b.innerText||'').trim() === 'Опубликовать')
    .map(b => ({tid: b.getAttribute('data-testid') || '', inDlg: root.contains(b),
                r: (() => { const q = b.getBoundingClientRect();
                  return [Math.round(q.x), Math.round(q.y), Math.round(q.width), Math.round(q.height)]; })()}));
  return JSON.stringify({date: attrs(date), time: attrs(time_), publishButtons: btns,
    dialogs: [...document.querySelectorAll('[role=dialog]')].map(e => ({
      h: Math.round(e.getBoundingClientRect().height), text: (e.innerText||'').slice(0,60)}))});
})()"""
print(json.dumps(json.loads(t.js(INFO)), ensure_ascii=False, indent=1))

# клик по полю даты — вдруг откроется календарь
CLICK_DATE = r"""(() => {
  const date = [...document.querySelectorAll('input[type=text]')][0];
  if (!date) return 'нет поля';
  date.scrollIntoView({block: 'center'});
  const r = date.getBoundingClientRect();
  return JSON.stringify({x: Math.round(r.x + r.width/2), y: Math.round(r.y + r.height/2)});
})()"""
pos = json.loads(t.js(CLICK_DATE))
for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
    t.call("Input.dispatchMouseEvent", type=kind, x=pos["x"], y=pos["y"],
           button="left", clickCount=1)
    time.sleep(0.15)
time.sleep(1.5)
POPUP = r"""(() => {
  const cands = [...document.querySelectorAll('div,[role=dialog],[class*=calendar],[class*=Calendar],[class*=datepicker],[class*=DatePicker],[class*=popup],[class*=Popup]')]
    .filter(e => { const r = e.getBoundingClientRect();
      return r.height > 120 && r.width > 150 && r.height < 700 && r.top > 100; })
    .map(e => ({cls: (e.className||'').toString().slice(0,50),
      r: [Math.round(e.getBoundingClientRect().x), Math.round(e.getBoundingClientRect().y)],
      text: (e.innerText||'').replace(/\n+/g,' | ').slice(0,300)}));
  const days = [...document.querySelectorAll('[class*=calendar] *,[class*=Calendar] *')]
    .filter(e => /^\d{1,2}$/.test((e.innerText||'').trim())).length;
  return JSON.stringify({cands: cands.slice(0,6), dayCells: days});
})()"""
print("\nPOPUP after click date:")
print(json.dumps(json.loads(t.js(POPUP)), ensure_ascii=False, indent=1)[:2500])
t.shot(ROOT / "shots" / "date-picker.png")
print("shot: shots/date-picker.png")
