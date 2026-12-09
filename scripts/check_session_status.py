"""Проверка живости сессии Дзена через редакторский API.

Запуск:  python scripts/check_session_status.py
Печатает "STATUS <код>" — 200 значит сессия жива, 401 — истекла.

Важно: редакторский API требует заголовок x-csrf-token (window._csrfToken),
иначе даже при живой сессии приходит 400 invalid-csrf-token-error.
Относительный fetch нужно выполнять на вкладке dzen.ru (на passport.yandex.ru
он падает с "Failed to fetch").
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

PUBLISHER_ID = "6b03b148397a0d2ee6fd26d9"
URL = (
    "/editor-api/v3/publications?publisherId=%s&state=pending&take=1" % PUBLISHER_ID
)

EXPR = """
(async () => {
  const tok = window._csrfToken;
  if (!tok) return {status: -1};
  try {
    const r = await fetch(%s, {credentials: 'include',
      headers: {'x-csrf-token': tok, 'content-type': 'application/json'}});
    const out = {status: r.status};
    if (r.ok) {
      try {
        const j = await r.json();
        out.pending = (j.drafts || []).length;
        out.total = j.total !== undefined ? j.total : null;
      } catch (e) { out.pendingErr = e.message; }
    }
    return out;
  } catch (e) { return {status: 'ERR:' + e.message}; }
})()
""" % json.dumps(URL)


def main() -> None:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [p for p in pages if (p.get("url") or "").startswith("https://dzen.ru/")]
    page = dzen[0] if dzen else (pages[0] if pages else None)
    if page is None:
        print("STATUS 0")
        sys.exit(0)
    tab = cdp.Tab(page["webSocketDebuggerUrl"])
    # 400 invalid-csrf-token бывает транзиентным (ротация токена на вкладке),
    # поэтому 200 и 401 считаем окончательными, остальное перепроверяем.
    res = {}
    for attempt in range(3):
        res = tab.js(EXPR) or {}
        status = res.get("status")
        if status in (200, 401):
            break
        time.sleep(1.5)
    print("STATUS", res.get("status"))
    if "pending" in res:
        print("PENDING", res["pending"])
    if "total" in res:
        print("TOTAL", res["total"])


if __name__ == "__main__":
    main()
