"""Probe 2: ищем вход в создание публикации (Создать / Написать / +)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

URLS = [
    "https://dzen.ru/profile/editor/ponjatno-pro.ru",
    "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft",
]


def dump(t, label: str) -> None:
    print("\n=== %s ===" % label)
    print("url:", t.js("location.href"))
    raw = t.js("""(() => {
      const out = [];
      const push = (el, why) => {
        const txt = (el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 50);
        const aria = el.getAttribute('aria-label') || '';
        const title = el.getAttribute('title') || '';
        out.push({why, tag: el.tagName, txt, aria, title,
                  href: el.getAttribute('href') || '',
                  id: el.id || ''});
      };
      document.querySelectorAll('button, a, [role=button]').forEach(el => {
        const blob = ((el.textContent || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' +
                      (el.getAttribute('title') || '')).toLowerCase();
        if (/создать|написать|новая|новый|добавить|плюс|create|new/.test(blob)) push(el, 'kw');
      });
      return JSON.stringify(out.slice(0, 40));
    })()""")
    for it in json.loads(raw or "[]"):
        print("%-5s %-6s txt=%-28s aria=%-18s title=%-12s href=%s"
              % (it["why"], it["tag"], it["txt"], it["aria"], it["title"], it["href"]))


def main() -> None:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    t = cdp.Tab((dzen or tabs)[0]["webSocketDebuggerUrl"])
    for url in URLS:
        t.goto(url, wait=6)
        dump(t, url)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
