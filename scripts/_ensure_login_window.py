import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

pages = [t for t in cdp.tabs() if t.get("type") == "page"]
login = [p for p in pages if "passport.yandex.ru" in (p.get("url") or "")]
if login:
    p = login[0]
    tab = cdp.Tab(p["webSocketDebuggerUrl"], timeout=30)
    tab.call("Target.activateTarget", targetId=p["id"])
    tab.bring_to_front()
    print("FOCUSED", (p.get("url") or "")[:90])
    sys.exit(0)

import open_captcha_window as ocw
url = "https://passport.yandex.ru/auth?retpath=https%3A%2F%2Fdzen.ru%2Fprofile%2Feditor%2Fponjatno-pro.ru%2Fpublications"
target = ocw.open_window(url)
print("OPENED", bool(target))
sys.exit(0 if target else 1)
