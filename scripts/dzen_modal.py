#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разбор панели публикации Дзена: DOM, кнопки, сетевые запросы.

    python scripts/dzen_modal.py inspect <url>
    python scripts/dzen_modal.py confirm <url>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        return 0 if "dzen.ru/profile/editor" in u else (9 if u.startswith("about:") else 5)

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def click_at(t: cdp.Tab, x: float, y: float):
    t.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    time.sleep(0.25)
    t.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    time.sleep(0.12)
    t.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)


def find_button(t: cdp.Tab, text: str) -> dict | None:
    raw = t.js("""(() => {
      const els = [...document.querySelectorAll('button,[role=button],a')]
        .filter(e => ((e.textContent||'').trim()) === %s);
      return JSON.stringify(els.map(e => { const r = e.getBoundingClientRect();
        const cs = getComputedStyle(e);
        return {tag: e.tagName, cls: (e.className||'').toString().slice(0,120),
                x: r.x + r.width/2, y: r.y + r.height/2, w: r.width, h: r.height,
                disabled: e.disabled === true, hidden: cs.visibility === 'hidden' || cs.display === 'none',
                inDialog: !!e.closest('[role=dialog],[class*=modal],[class*=Modal]')}; })); })()"""
                  % json.dumps(text))
    arr = json.loads(raw or "[]")
    return arr


def dump_state(t: cdp.Tab) -> dict:
    raw = t.js("""(() => {
      const dialogs = [...document.querySelectorAll('[role=dialog],[class*=modal],[class*=Modal],[class*=overlay]')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width > 200 && r.height > 100; });
      return JSON.stringify({
        url: location.href,
        dialogs: dialogs.map(d => ({cls: (d.className||'').toString().slice(0,140),
          text: (d.innerText||'').slice(0,600),
          buttons: [...d.querySelectorAll('button')].map(b => (b.textContent||'').trim())})),
        buttons: [...document.querySelectorAll('button')].map(b => (b.textContent||'').trim()).filter(Boolean).slice(0,30)
      }); })()""")
    return json.loads(raw or "{}")


def capture_start(t: cdp.Tab):
    t.call("Network.enable")
    t.call("Page.enable")


def capture_drain(t: cdp.Tab, seconds: float) -> list[dict]:
    out = []
    t.ws.settimeout(0.8)
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        m = data.get("method", "")
        p = data.get("params", {})
        if m == "Network.requestWillBeSent":
            r = p["request"]
            out.append({"kind": "req", "id": p["requestId"], "method": r["method"],
                        "url": r["url"], "body": (r.get("postData") or "")[:3000]})
        elif m == "Network.responseReceived":
            r = p["response"]
            out.append({"kind": "resp", "id": p["requestId"], "status": r["status"], "url": r["url"]})
        elif m == "Runtime.consoleAPICalled":
            pass
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    cmd = args[0] if args else "inspect"
    url = args[1] if len(args) > 1 else None
    if not url:
        raise SystemExit("нужен url")

    t = tab()
    capture_start(t)
    t.call("Page.navigate", url=url)
    time.sleep(6)
    print("url:", t.js("location.href"))

    btns = find_button(t, "Опубликовать")
    print("кнопки «Опубликовать»:", json.dumps(btns, ensure_ascii=False)[:800])
    if not btns:
        print("нет кнопки; текст страницы:", str(t.js("document.body.innerText"))[:600].replace("\n", " | "))
        t.shot(ROOT / "shots" / "modal-nobutton.png")
        return

    target = [b for b in btns if b["w"] > 0 and not b["hidden"]]
    if not target:
        print("кнопка скрыта")
        return
    b = target[0]
    print("клик по", b["tag"], b["cls"][:60])
    click_at(t, b["x"], b["y"])
    time.sleep(4)

    state = dump_state(t)
    print("\n--- ПОСЛЕ КЛИКА ---")
    print("url:", state.get("url"))
    print("диалогов:", len(state.get("dialogs", [])))
    for d in state.get("dialogs", []):
        print(" dialog", d["cls"][:80], "| кнопки:", d["buttons"])
        print("   текст:", d["text"].replace("\n", " | ")[:400])
    print("все кнопки:", state.get("buttons"))
    t.shot(ROOT / "shots" / ("modal-after-%s.png" % cmd))

    events = capture_drain(t, 1.0)
    api = [e for e in events if e["kind"] == "req" and ("api" in e["url"] or "/media" in e["url"])]
    print("\n--- API-запросы:", len(api))
    for e in api:
        print(e["method"], e["url"][:180])
        if e["body"]:
            print("   body:", e["body"][:1200].replace("\n", " "))

    if cmd == "confirm":
        # ищем кнопку подтверждения в диалоге
        cands = find_button(t, "Опубликовать")
        inner = [c for c in cands if c["inDialog"] and c["w"] > 0 and not c["hidden"]]
        if inner:
            c = inner[-1]
            print("\nподтверждаю в диалоге:", c)
            click_at(t, c["x"], c["y"])
            time.sleep(5)
            ev2 = capture_drain(t, 1.0)
            for e in ev2:
                if e["kind"] == "req" and ("api" in e["url"] or "/media" in e["url"]):
                    print("CONFIRM-REQ", e["method"], e["url"][:180])
                    if e["body"]:
                        print("   body:", e["body"][:1500])
            print("url после:", t.js("location.href"))
            print("тост:", str(t.js("document.body.innerText")).replace("\n", " | ")[:500])
            t.shot(ROOT / "shots" / "modal-confirmed.png")
        else:
            print("\nкнопки подтверждения внутри диалога не найдено")


if __name__ == "__main__":
    main()
