"""Probe 4: клик по add-publication-button — что открывается и какой pubid создаётся."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"

CLICK = """(() => {
  const b = document.querySelector('[data-testid="add-publication-button"]');
  if (!b) return 'no-button';
  b.scrollIntoView({block:'center'});
  b.click();
  return 'clicked';
})()"""

MENU = """(() => {
  const out = [];
  document.querySelectorAll('button, a, [role=menuitem], li').forEach(el => {
    const txt = (el.textContent || '').trim().replace(/\\s+/g, ' ');
    if (!txt || txt.length > 60) return;
    out.push({tag: el.tagName, txt, href: el.getAttribute('href') || '',
              dt: el.getAttribute('data-testid') || ''});
  });
  return JSON.stringify(out.slice(0, 50));
})()"""


def main() -> None:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    t = cdp.Tab((dzen or tabs)[0]["webSocketDebuggerUrl"])
    t.goto(URL, wait=7)
    print("click:", t.js(CLICK))
    time.sleep(2.5)
    print("url after click:", t.js("location.href"))
    print("--- visible controls ---")
    for it in json.loads(t.js(MENU) or "[]"):
        if it["dt"] or it["href"]:
            print("%-6s dt=%-28s href=%-40s %s" % (it["tag"], it["dt"], it["href"], it["txt"][:30]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
