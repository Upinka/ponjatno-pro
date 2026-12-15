import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.goto('https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/publications-stat', wait=8)
info = tab.js("JSON.stringify({title: document.title, text: (document.body.innerText||'').slice(0,1200), btns: [...document.querySelectorAll('button')].map(b=>(b.innerText||'').trim()).filter(Boolean).slice(0,12)})")
print(str(info)[:1600])
