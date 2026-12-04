"""Probe: как создать черновик в Студии Дзена (поиск кнопки «Создать»)."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications"


def main() -> None:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    print("tabs:", len(tabs), "| dzen:", [t.get("url") for t in dzen][:3])
    t = cdp.Tab((dzen or tabs)[0]["webSocketDebuggerUrl"])
    t.goto(URL, wait=6)
    print("url:", t.js("location.href"))
    raw = t.js("""(() => {
      const out = [];
      document.querySelectorAll('button, a').forEach(el => {
        const txt = (el.textContent || '').trim().replace(/\\s+/g, ' ');
        if (!txt || txt.length > 40) return;
        out.push({tag: el.tagName, txt: txt, href: el.getAttribute('href') || '',
                  cls: (el.className || '').toString().slice(0, 60)});
      });
      return JSON.stringify(out.slice(0, 120));
    })()""")
    items = json.loads(raw or "[]")
    seen = set()
    for it in items:
        key = (it["tag"], it["txt"], it["href"])
        if key in seen:
            continue
        seen.add(key)
        print("%-6s %-32s %s" % (it["tag"], it["txt"], it["href"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
