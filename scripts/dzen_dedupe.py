#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Чистка дублей в Дзене: удаление черновиков, дублирующих опубликованное.

    python scripts/dzen_dedupe.py plan            — показать план
    python scripts/dzen_dedupe.py delete <id>     — удалить одну публикацию
    python scripts/dzen_dedupe.py run             — выполнить весь план
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cdp  # noqa: E402

CH = "6b03b148397a0d2ee6fd26d9"
PLAN = ROOT / "dzen-manual" / "dedupe-plan.json"
RESULT = ROOT / "dzen-manual" / "dedupe-result.json"

FETCH_JS = """(async () => {
  const r = await fetch(%s, {method: %s, credentials: 'include',
    headers: {'x-csrf-token': window._csrfToken, 'content-type': 'application/json'},
    body: %s});
  const t = await r.text();
  return JSON.stringify({status: r.status, body: t.slice(0, 2000)});
})()"""


def tab() -> cdp.Tab:
    """Рабочая вкладка — любая dzen, кроме вкладки с капчей."""
    pages = [t for t in cdp.tabs() if t.get("type") == "page"]
    dzen = [t for t in pages if "dzen.ru" in (t.get("url") or "")]

    def score(t):
        u = t.get("url") or ""
        if "dzen.ru/profile/editor" in u:
            return 0
        if "dzen.ru" in u:
            return 1
        return 9

    dzen.sort(key=score)
    return cdp.Tab(dzen[0]["webSocketDebuggerUrl"])


def api(t: cdp.Tab, method: str, path: str, body=None) -> dict:
    raw = t.js(FETCH_JS % (json.dumps(path), json.dumps(method),
                           json.dumps(json.dumps(body)) if body is not None else "null"))
    return json.loads(raw or "{}")


def delete_one(t: cdp.Tab, pubid: str) -> dict:
    # 1) delete-publication (используется студией для удаления)
    path = "/editor-api/v2/delete-publication?id=%s&publisherId=%s" % (pubid, CH)
    res = api(t, "POST", path, {})
    status = res.get("status")
    if status in (200, 204):
        return {"ok": True, "endpoint": "POST /editor-api/v2/delete-publication", "status": status}
    first = res.get("body", "")[:300]
    # 2) DELETE /publisher/:id/publications/:pubid
    path2 = "/editor-api/v2/publisher/%s/publications/%s" % (CH, pubid)
    res2 = api(t, "DELETE", path2)
    if res2.get("status") in (200, 204):
        return {"ok": True, "endpoint": "DELETE /publisher/:id/publications/:pubid",
                "status": res2.get("status")}
    return {"ok": False, "first": {"status": status, "body": first},
            "second": {"status": res2.get("status"), "body": res2.get("body", "")[:300]}}


def exists(t: cdp.Tab, pubid: str) -> bool:
    res = api(t, "GET", "/editor-api/v2/publisher/%s/publication/%s" % (CH, pubid))
    return res.get("status") == 200


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    cmd = args[0] if args else "plan"
    t = tab()

    if cmd == "delete":
        pubid = args[1]
        info = delete_one(t, pubid)
        time.sleep(1)
        info["exists_after"] = exists(t, pubid)
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return

    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if cmd == "plan":
        for item in plan:
            print("%-6s %s | %s | %s" % (item["kind"], item["id"], item["title"][:55], item["reason"]))
        print("всего:", len(plan))
        return

    if cmd == "run":
        results = []
        for item in plan:
            if item.get("skip"):
                print("пропуск", item["id"])
                continue
            print("удаляю %-6s %s | %s" % (item["kind"], item["id"], item["title"][:50]))
            info = delete_one(t, item["id"])
            time.sleep(1)
            gone = not exists(t, item["id"])
            info["gone"] = gone
            item["deleted"] = bool(info.get("ok")) and gone
            results.append({**item, **info})
            print("   ->", "удалён" if item["deleted"] else "НЕ УДАЛЁН", json.dumps(info, ensure_ascii=False)[:200])
            time.sleep(2)
        RESULT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\nудалено:", sum(1 for r in results if r.get("deleted")), "из", len(results))
        return

    raise SystemExit("команды: plan | delete <id> | run")


if __name__ == "__main__":
    main()
