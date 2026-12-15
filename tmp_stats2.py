import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const rows = [...document.querySelectorAll('tr, [role=row], [class*=row]')]
    .map(r => (r.innerText||'').replace(/\\n+/g,' | ').trim())
    .filter(t => t.length > 20 && /\\d/.test(t));
  return JSON.stringify({rows: rows.slice(0,5), n: rows.length});
})()"""
print(str(tab.js(js))[:1800])
