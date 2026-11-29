#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перехват реального запроса публикации Дзена через CDP Fetch (без отправки).

    python scripts/dzen_capture.py <url-редактора>

Открывает черновик, нажимает «Опубликовать» -> «Опубликовать» в панели,
ловит POST на /editor-api/v2/update-publication-content-and-publish,
сохраняет тело в shots/publish-body.json и обрывает запрос (публикации НЕ будет).
"""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CHANNEL_ID = "6b03b148397a0d2ee6fd26d9"
PATTERN = "*update-publication-content-and-publish*"
OUT = ROOT / "shots" / "publish-body.json"


def tab() -> cdp.Tab:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]

    def score(t):
        u = t.get("url") or ""
        return 0 if "dzen.ru/profile/editor" in u else 9

    pages.sort(key=score)
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def js_click(t: cdp.Tab, selector_js: str) -> str:
    return str(t.js("(() => { const b = %s; if (!b) return 'НЕ НАЙДЕНО'; b.click(); return 'ok'; })()"
                    % selector_js))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    url = sys.argv[1] if len(sys.argv) > 1 else None
    if not url:
        raise SystemExit("нужен url редактора")

    t = tab()
    t.call("Page.enable")
    t.call("Fetch.enable", patterns=[{"urlPattern": PATTERN, "requestStage": "Request"}])
    t.call("Page.navigate", url=url)
    time.sleep(6)
    print("url:", t.js("location.href"))

    print("клик Опубликовать:", js_click(t, "([...document.querySelectorAll('button')].find(b => (b.textContent||'').trim() === 'Опубликовать'))"))
    time.sleep(3)
    print("кнопки в панели:", t.js("JSON.stringify([...document.querySelectorAll('button')].map(b=>(b.textContent||'').trim()).filter(Boolean).slice(0,20))"))

    # подтверждение внутри модалки
    print("клик подтверждения:", js_click(t, """([...document.querySelectorAll('button')]
        .filter(b => (b.textContent||'').trim() === 'Опубликовать' && b.closest('[class*=modal]'))
        .pop())"""))

    # ждём requestPaused
    t.ws.settimeout(1.0)
    deadline = time.time() + 15
    captured = None
    while time.time() < deadline and captured is None:
        try:
            data = json.loads(t.ws.recv())
        except Exception:
            continue
        if data.get("method") == "Fetch.requestPaused":
            p = data["params"]
            req = p["request"]
            print("\nПЕРЕХВАЧЕНО:", req["method"], req["url"])
            body = req.get("postData") or ""
            if not body and p.get("request", {}).get("postDataEntries"):
                body = "".join(base64.b64decode(e["bytes"]).decode("utf-8", "replace")
                               for e in p["request"]["postDataEntries"])
            captured = {"method": req["method"], "url": req["url"],
                        "headers": req.get("headers"), "body": body}
            # не отправляем запрос
            t.call("Fetch.failRequest", requestId=p["requestId"], errorReason="Aborted")
            print("запрос оборван (публикации не было)")

    t.call("Fetch.disable")

    if captured is None:
        print("\nзапрос публикации не появился")
        print("кнопки:", t.js("JSON.stringify([...document.querySelectorAll('button')].map(b=>(b.textContent||'').trim()).filter(Boolean).slice(0,20))"))
        t.shot(ROOT / "shots" / "capture-fail.png")
        return

    OUT.write_text(json.dumps(captured, ensure_ascii=False, indent=1), encoding="utf-8")
    print("тело сохранено:", OUT, len(captured["body"]), "байт")
    try:
        parsed = json.loads(captured["body"])
        print("ключи тела:", sorted(parsed.keys()))
    except Exception:
        print("тело не JSON:", captured["body"][:500])
    t.shot(ROOT / "shots" / "capture-ok.png")


if __name__ == "__main__":
    main()
