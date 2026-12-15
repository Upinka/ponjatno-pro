import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.js("""(() => { const el=[...document.querySelectorAll('*')].find(x => x.children.length===0 && (x.innerText||'').trim()==='Публикации'); if(el){el.click(); return true;} return false; })()""")
time.sleep(6)
info = tab.js("JSON.stringify({text: (document.body.innerText||'').slice(0,1500)})")
print(str(info)[:1700])
