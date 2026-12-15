import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const rows = [...document.querySelectorAll('[role=row], tr')].filter(r => /Опубликовано/.test(r.innerText||''));
  const r = rows[0];
  if (!r) return JSON.stringify({n:0});
  const leaves = [...r.querySelectorAll('*')].filter(el => el.children.length===0 && (el.innerText||'').trim())
    .map(el => ({t:(el.innerText||'').trim().slice(0,40), x:Math.round(el.getBoundingClientRect().left), y:Math.round(el.getBoundingClientRect().top)}));
  return JSON.stringify({n: rows.length, tag: r.tagName, leaves: leaves.slice(-14)});
})()"""
print(str(tab.js(js))[:1400])
