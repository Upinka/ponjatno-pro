import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.js("window.scrollTo(0, document.body.scrollHeight); true")
time.sleep(2)
js = """(() => {
  const t = document.body.innerText || '';
  const m = t.match(/.{0,60}(показать|ещё|еще|страниц|1-30|1–30|из 120|120).{0,60}/gi) || [];
  const links = [...document.querySelectorAll('a')].map(a=>({t:(a.innerText||'').trim().slice(0,30), h:a.getAttribute('href')})).filter(x=>x.h && /stat|page|offset|publicat/i.test(x.h)).slice(0,10);
  return JSON.stringify({hits:m.slice(0,8), links, len:t.length});
})()"""
print(str(tab.js(js))[:1200])
