#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Удаляет из Студии Дзена «фрагменты» — посты-обрывки без обложки.

Фрагменты — это публикации, чей заголовок не совпадает ни с одной статьёй
из queue.json (первая строка текста = кусок статьи: абзац или подзаголовок).
Их создал Telegram-кросспостинг из текстовых частей (до перехода на один пост).

    python scripts/dzen_cleanup_fragments.py --dry-run
    python scripts/dzen_cleanup_fragments.py --delete
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cdp  # noqa: E402

OPEN_JS = """(() => {
  const out=[]; const seen=new Set();
  for (const a of document.querySelectorAll('a[href^="/a/"]')) {
    const h=a.getAttribute('href'); if(seen.has(h)) continue;
    const t=(a.innerText||'').trim(); if(!t) continue;
    seen.add(h); out.push({h, t:t.slice(0,200)});
  }
  return JSON.stringify(out);
})()"""


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def page_tab():
    pages = [t for t in cdp.tabs() if t.get("type") == "page"
             and "dzen.ru" in (t.get("url") or "")
             and "publications" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки publications")
    return cdp.Tab(pages[0]["webSocketDebuggerUrl"])


def scroll_all(tab, steps: int = 40) -> None:
    for _ in range(steps):
        before = tab.js("document.querySelectorAll('a[href^=\"/a/\"]').length")
        tab.js("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(0.9)
        after = tab.js("document.querySelectorAll('a[href^=\"/a/\"]').length")
        if str(before) == str(after) and _ > 5:
            break
    tab.js("window.scrollTo(0, 0)")
    time.sleep(1)


def find_fragments(tab, titles: set[str]) -> list[dict]:
    data = json.loads(str(tab.js(OPEN_JS)))
    frags = []
    seen = set()
    for x in data:
        h = x["h"]
        if h in seen:
            continue
        seen.add(h)
        first = norm(x["t"].split("\n")[0])
        # обрезанные троеточием заголовки тоже сверяем по началу
        if first in titles:
            continue
        if any(first and t.startswith(first[:40]) for t in titles if len(first) >= 25):
            continue
        frags.append(x)
    return frags


def delete_one(tab, href: str) -> bool:
    # 0. прокрутить список, пока строка не отрисуется (виртуальный список)
    found = False
    for _ in range(80):
        if str(tab.js("!!document.querySelector('a[href=%s]')" % json.dumps(href))).lower() == "true":
            found = True
            break
        tab.js("window.scrollBy(0, 900)")
        time.sleep(0.4)
    if not found:
        return False
    # 1. кнопка меню в строке этой публикации
    js = """(href) => {
      const a=[...document.querySelectorAll('a')].find(x=>x.getAttribute('href')===href);
      if(!a) return 'нет ссылки';
      a.scrollIntoView({block:'center'});
      let el=a;
      for(let i=0;i<12&&el;i++){ el=el.parentElement; if(el && el.querySelector('button[aria-label="Меню публикации"]')) break; }
      const b=el && el.querySelector('button[aria-label="Меню публикации"]');
      if(!b) return 'нет кнопки меню';
      b.click(); return 'ok';
    }"""
    r = str(tab.js("(" + js + ")(%s)" % json.dumps(href)))
    if r != "ok":
        return False
    time.sleep(1.5)
    # 2. пункт «Удалить» в открытом меню (последний видимый)
    r2 = str(tab.js("""(() => { const els=[...document.querySelectorAll('button,div,span,li,a')].filter(x=>{ if((x.innerText||'').trim()!=='Удалить') return false; const r=x.getBoundingClientRect(); return r.width>0&&r.height>0; }); if(!els.length) return 'нет Удалить'; els[els.length-1].click(); return 'ok'; })()"""))
    if r2 != "ok":
        return False
    time.sleep(1.5)
    # 3. подтверждение в диалоге
    r3 = str(tab.js("""(() => { const btns=[...document.querySelectorAll('button')].filter(b=>(b.innerText||'').trim()==='Удалить' && b.getBoundingClientRect().width>0); if(!btns.length) return 'нет кнопки подтверждения'; btns[btns.length-1].click(); return 'ok'; })()"""))
    if r3 != "ok":
        return False
    time.sleep(2.5)
    js_gone = "(()=>!document.querySelector('a[href=%s]'))()" % json.dumps(href)
    gone = str(tab.js(js_gone))
    return gone in ("True", "true")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dry = "--dry-run" in sys.argv
    do_delete = "--delete" in sys.argv
    q = json.loads((ROOT / "dzen-manual" / "queue.json").read_text(encoding="utf-8"))
    titles = {norm(r.get("title") or "") for r in q}
    tab = page_tab()
    if "publications" not in str(tab.js("location.href")):
        tab.goto("https://dzen.ru/profile/editor/ponjatno-pro.ru/publications", wait=8)
        time.sleep(3)
    scroll_all(tab)
    frags = find_fragments(tab, titles)
    print("фрагментов найдено:", len(frags))
    for x in frags:
        print("  ", x["h"], "|", x["t"].split("\n")[0][:80])
    if dry or not do_delete:
        print("dry-run: ничего не удалено (нужен --delete)")
        return
    ok = 0
    for x in frags:
        try:
            if delete_one(tab, x["h"]):
                ok += 1
                print("удалён:", x["h"], "|", x["t"].split("\n")[0][:50])
            else:
                print("НЕ удалён:", x["h"], "|", x["t"].split("\n")[0][:50])
        except Exception as exc:
            print("ошибка на", x["h"], str(exc)[:80])
        time.sleep(1.0)
    print("удалено:", ok, "из", len(frags))


if __name__ == "__main__":
    main()
