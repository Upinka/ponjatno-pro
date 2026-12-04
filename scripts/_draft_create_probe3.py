"""Probe 3: все кнопки страницы публикаций (иконочные в том числе)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

URL = "https://dzen.ru/profile/editor/ponjatno-pro.ru/publications?state=draft"

JS = """(() => {
  const out = [];
  document.querySelectorAll('button, [role=button], a').forEach((el, i) => {
    const attrs = {};
    for (const a of el.attributes) attrs[a.name] = a.value.slice(0, 80);
    out.push({i, tag: el.tagName,
      txt: (el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 40),
      attrs});
  });
  return JSON.stringify(out.slice(0, 80));
})()"""


def main() -> None:
    tabs = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in tabs if "dzen.ru" in (t.get("url") or "")]
    t = cdp.Tab((dzen or tabs)[0]["webSocketDebuggerUrl"])
    t.goto(URL, wait=7)
    print("url:", t.js("location.href"))
    for it in json.loads(t.js(JS) or "[]"):
        a = it["attrs"]
        key = {k: v for k, v in a.items()
               if k in ("data-testid", "aria-label", "title", "id", "name", "href", "class")}
        print("%2d %-6s txt=%-26s %s" % (it["i"], it["tag"], it["txt"], json.dumps(key, ensure_ascii=False)[:190]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
