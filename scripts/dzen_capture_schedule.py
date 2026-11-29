#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перехват реального запроса отложенной публикации Дзена (без публикации).

Открывает черновик, открывает панель «Публикация», ставит галочку
«Опубликовать позже», выбирает дату в календаре, вписывает время, включает
перехват Fetch на /editor-api/v2/update-publication-content-and-publish,
нажимает «Опубликовать» и ОБРЫВАЕТ запрос — материал не публикуется, но тело
запроса сохраняется в shots/schedule-capture.json.

    python scripts/dzen_capture_schedule.py <pubid> "2026-11-30 09:00" [--shot]

Что изучено живьём:
  * дата — readOnly-поле с календарём (article-editor-desktop--datepicker__datepicker)
    показывает текущий и следующий месяц, день выбирается кликом;
  * время — обычное поле ввода, принимает "HH:MM";
  * кнопка отправки в панели — не <button>, а элемент с текстом «Опубликовать»
    (у кнопки в шапке есть data-testid=article-publish-btn, её исключаем).
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cdp  # noqa

CHANNEL = "6b03b148397a0d2ee6fd26d9"
EDITOR = "https://dzen.ru/profile/editor/id/%s/%s/edit"
PATTERN = "*update-publication-content-and-publish*"
OUT = ROOT / "shots" / "schedule-capture.json"
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря"]
MONTHS_NOM = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль",
              "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]


def tab():
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    pages.sort(key=lambda t: 0 if "dzen.ru" in (t.get("url") or "") else 9)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def click_at(t, x, y, pause=0.15):
    t.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    for kind in ("mousePressed", "mouseReleased"):
        t.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
        time.sleep(0.08)
    time.sleep(pause)


TICK_LATER = r"""(() => {
  const box = [...document.querySelectorAll('input[type=checkbox]')]
    .find(b => /позже/i.test(((b.closest('label') || b.parentElement || {}).innerText || '')));
  if (!box) return 'нет чекбокса «Опубликовать позже»';
  if (!box.checked) box.click();
  return 'ok: ' + box.checked;
})()"""

DATE_FIELD = r"""(() => {
  const inp = [...document.querySelectorAll('input[type=text]')]
    .find(i => /^\d{1,2}\s+\S+\s+\d{4}$/.test(i.value) || i.readOnly);
  if (!inp) return 'нет поля даты';
  inp.scrollIntoView({block: 'center'});
  const r = inp.getBoundingClientRect();
  return JSON.stringify({x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
                         value: inp.value});
})()"""

PICK_DAY = r"""(() => {
  const dp = document.querySelector('[class*=datepicker__datepicker]');
  if (!dp) return 'нет календаря';
  const target = %s;                        // "Ноябрь 2026"
  const day = %d;
  const groups = [...dp.children];
  for (const g of groups) {
    if (!(g.innerText || '').includes(target)) continue;
    const cells = [...g.querySelectorAll('*')].filter(e =>
      (e.innerText || '').trim() === String(day) && e.children.length === 0);
    if (!cells.length) return 'в ' + target + ' нет ячейки ' + day;
    const c = cells[0];
    const r = c.getBoundingClientRect();
    return JSON.stringify({x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
                           text: (c.innerText || '').trim()});
  }
  return 'группа месяца не найдена; группы: ' + JSON.stringify(groups.map(g => (g.innerText || '').split('\n')[0]));
})()"""

TIME_FIELD = r"""(() => {
  const inp = [...document.querySelectorAll('input[type=text]')]
    .find(i => /^\d{1,2}:\d{2}$/.test(i.placeholder || '') || /^\d{1,2}:\d{2}$/.test(i.value));
  if (!inp) return 'нет поля времени';
  inp.scrollIntoView({block: 'center'});
  const r = inp.getBoundingClientRect();
  return JSON.stringify({x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
                         value: inp.value});
})()"""

VALUES = r"""(() => JSON.stringify(
  [...document.querySelectorAll('input[type=text]')].map(i => [i.readOnly, i.value])))()"""

SUBMIT = r"""(() => {
  // кнопка отправки в панели: data-testid=publish-btn, подпись меняется на
  // «Опубликовать позже», когда включена отложенная публикация
  const btn = document.querySelector('[data-testid=publish-btn]');
  if (!btn) return 'нет кнопки [data-testid=publish-btn]';
  const r = btn.getBoundingClientRect();
  return JSON.stringify({tag: btn.tagName.toLowerCase(),
    text: (btn.innerText || '').trim(),
    cls: (btn.className || '').toString().slice(0, 60),
    x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
    h: Math.round(r.height)});
})()"""


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    pubid = sys.argv[1]
    when = dt.datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M")
    shot = "--shot" in sys.argv
    date_text = "%d %s %d" % (when.day, MONTHS[when.month - 1], when.year)
    month_label = "%s %d" % (MONTHS_NOM[when.month - 1], when.year)
    print("цель: %s %s (%s)" % (date_text, when.strftime("%H:%M"), month_label))

    t = tab()
    t.bring_to_front()
    t.goto(EDITOR % (CHANNEL, pubid), wait=7)
    print("статья:", t.js("document.title"))
    t.js("(() => { const b = document.querySelector('[data-testid=article-publish-btn]');"
         " if (b) b.click(); return 1; })()")
    time.sleep(2.5)
    print("галочка:", t.js(TICK_LATER))
    time.sleep(1.2)
    print("до:", (t.js(VALUES) or "")[:160])

    # --- дата через календарь
    df = t.js(DATE_FIELD)
    if not df or not df.startswith("{"):
        raise SystemExit("поле даты не найдено: %s" % df)
    df = json.loads(df)
    click_at(t, df["x"], df["y"], pause=1.2)
    pick = t.js(PICK_DAY % (json.dumps(month_label), when.day))
    print("календарь:", pick)
    if pick and pick.startswith("{"):
        p = json.loads(pick)
        click_at(t, p["x"], p["y"], pause=1.0)

    # --- время
    tf = t.js(TIME_FIELD)
    if not tf or not tf.startswith("{"):
        raise SystemExit("поле времени не найдено: %s" % tf)
    tf = json.loads(tf)
    click_at(t, tf["x"], tf["y"], pause=0.3)
    t.call("Input.dispatchKeyEvent", type="keyDown", key="a", code="KeyA",
           modifiers=2, windowsVirtualKeyCode=65)
    t.call("Input.dispatchKeyEvent", type="keyUp", key="a", code="KeyA",
           modifiers=2, windowsVirtualKeyCode=65)
    t.call("Input.insertText", text=when.strftime("%H:%M"))
    time.sleep(0.8)

    vals = t.js(VALUES)
    print("после:", (vals or "")[:200])
    if shot:
        try:
            t.shot(ROOT / "shots" / "schedule-dialog-filled.png")
            print("скриншот: shots/schedule-dialog-filled.png")
        except Exception as exc:
            print("скриншот не снят:", exc)

    if date_text not in (vals or ""):
        print("ВНИМАНИЕ: дата в поле не совпала с целевой — календарь не сработал")

    # --- перехват и отправка
    sub = t.js(SUBMIT)
    print("кнопка отправки:", sub)
    t.call("Fetch.enable", patterns=[{"urlPattern": PATTERN, "requestStage": "Request"}])
    if sub and sub.startswith("{"):
        s = json.loads(sub)
        click_at(t, s["x"], s["y"], pause=0.2)

    t.ws.settimeout(1.0)
    deadline = time.time() + 25
    captured = None
    while time.time() < deadline and captured is None:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        if data.get("method") == "Fetch.requestPaused":
            p = data["params"]
            req = p["request"]
            body = req.get("postData") or ""
            if not body and req.get("postDataEntries"):
                body = "".join(base64.b64decode(e["bytes"]).decode("utf-8", "replace")
                               for e in req["postDataEntries"])
            captured = {"method": req["method"], "url": req["url"],
                        "headers": req.get("headers"), "body": body,
                        "captured_at": dt.datetime.now().isoformat(timespec="seconds"),
                        "target_local": when.isoformat()}
            t.call("Fetch.failRequest", requestId=p["requestId"], errorReason="Aborted")
            print("ПЕРЕХВАЧЕНО и оборвано (публикации не было):", req["url"][:120])

    t.call("Fetch.disable")
    if captured is None:
        print("запрос не появился")
        try:
            t.shot(ROOT / "shots" / "schedule-capture-fail.png")
        except Exception:
            pass
        return

    OUT.write_text(json.dumps(captured, ensure_ascii=False, indent=1), encoding="utf-8")
    print("сохранено:", OUT, len(captured["body"]), "байт")
    try:
        parsed = json.loads(captured["body"])
        print("ключи тела:", sorted(parsed.keys()))
        for k in ("delayedPublicationFlagState", "requestedPublishTime",
                  "requestedPublishTimeIso", "id"):
            if k in parsed:
                print("  %s = %r" % (k, parsed[k]))
        prev = (parsed.get("preview") or {})
        print("  preview.image:", json.dumps(prev.get("image"), ensure_ascii=False)[:200])
        print("  tagsInput:", json.dumps(parsed.get("tagsInput"), ensure_ascii=False)[:200])
    except Exception as exc:
        print("тело не JSON:", exc, captured["body"][:300])


if __name__ == "__main__":
    main()
