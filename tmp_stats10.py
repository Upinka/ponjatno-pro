import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const r = [...document.querySelectorAll('[role=row], tr, [class*=row]')].find(x => /Новогодний бюджет/.test(x.innerText||''));
  if (!r) return 'нет';
  const cells = [...r.querySelectorAll('*')].filter(el => el.children.length === 0 && /^\\d[\\d\\s]*$/.test((el.innerText || '').trim()))
    .map(el => ({x: Math.round(el.getBoundingClientRect().left), tx: (el.innerText||'').trim(), cls: (el.className||'').toString().slice(0,40)}));
  return JSON.stringify(cells);
})()"""
print(str(tab.js(js))[:900])
