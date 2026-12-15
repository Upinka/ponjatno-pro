import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
for _ in range(8):
    tab.js("window.scrollTo(0, document.body.scrollHeight); true")
    time.sleep(1.5)
js = """(() => {
  const btns = [...document.querySelectorAll('button, [role=button], a')].map(b=>(b.innerText||'').trim()).filter(t=>t && t.length<40).slice(-15);
  const rows = [...document.querySelectorAll('tr')].filter(r=>/Опубликовано/.test(r.innerText||'')).length;
  const tail = (document.body.innerText||'').slice(-300);
  return JSON.stringify({rows, btns, tail});
})()"""
print(str(tab.js(js))[:1200])
