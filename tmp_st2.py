import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.goto('https://dzen.ru/profile/editor/ponjatno-pro.ru/publications', wait=6)
js = """(() => {
  return JSON.stringify([...document.querySelectorAll('a')].map(a => ({t:(a.innerText||'').trim().slice(0,30), h:a.getAttribute('href')})).filter(x => x.h && /stat|metric|analit/i.test(x.t + ' ' + x.h)));
})()"""
print(str(tab.js(js))[:900])
