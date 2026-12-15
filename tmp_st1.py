import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
for url in ('https://dzen.ru/profile/editor/ponjatno-pro.ru/statistics','https://dzen.ru/profile/editor/ponjatno-pro.ru/stats'):
    tab.goto(url, wait=7)
    info = tab.js("JSON.stringify({href: location.href, title: document.title, text: (document.body.innerText||'').slice(0,700)})")
    print(url, '->', str(info)[:900])
