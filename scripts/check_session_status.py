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


def _candidates(pages):
    """Вкладки dzen.ru: сначала редактор, потом остальные.

    На обычной странице статьи (dzen.ru/a/...) CSRF-токен не подходит к
    редакторскому API — приходит 400 invalid-csrf-token-error, хотя сессия жива.
    """
    dzen = [p for p in pages if (p.get("url") or "").startswith("https://dzen.ru/")]
    editor = [p for p in dzen if "/profile/editor" in (p.get("url") or "")]
    rest = [p for p in dzen if p not in editor]
    return editor + rest


def main() -> None:
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    cands = _candidates(pages)
    if not cands:
        print("STATUS 0")
        sys.exit(0)

    last = {}
    for page in cands:
        try:
            tab = cdp.Tab(page["webSocketDebuggerUrl"], timeout=60)
        except Exception as exc:  # вкладка закрылась между /json и подключением
            last = {"status": "ERR:%s" % exc}
            continue
        # 400 invalid-csrf-token бывает транзиентным (ротация токена на вкладке),
        # поэтому 200 и 401 считаем окончательными, остальное перепроверяем.
        for _ in range(2):
            last = tab.js(EXPR) or {}
            if last.get("status") in (200, 401):
                break
            time.sleep(1.5)
        if last.get("status") in (200, 401):
            break

    print("STATUS", last.get("status"))
    if "pending" in last:
        print("PENDING", last["pending"])
    if "total" in last:
        print("TOTAL", last["total"])


if __name__ == "__main__":
    main()
