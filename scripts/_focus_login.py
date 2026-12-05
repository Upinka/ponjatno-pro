import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

pages = [t for t in cdp.tabs() if t.get("type") == "page"]
login = [p for p in pages if "passport.yandex.ru" in (p.get("url") or "")]
if not login:
    print("NO_LOGIN_WINDOW")
    sys.exit(3)

p = login[0]
tab = cdp.Tab(p["webSocketDebuggerUrl"], timeout=30)
tab.call("Target.activateTarget", targetId=p["id"])
tab.bring_to_front()
body = (tab.js("document.body.innerText") or "").replace("\n", " | ")[:300]
print("URL:", p.get("url")[:120])
print("BODY:", body)
