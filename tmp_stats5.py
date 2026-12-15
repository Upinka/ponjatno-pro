import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const card = [...document.querySelectorAll('tr, [role=row]')].find(r => /Сантехник/.test(r.innerText||''));
  const cls = new Set();
  card.querySelectorAll('*').forEach(el => { (el.className||'').toString().split(' ').forEach(c => { if (/stat|metric|counter|number|value|views|reads/i.test(c)) cls.add(c); }); });
  const stats = [...card.querySelectorAll('[class*=stat], [class*=metric], [class*=counter]')].map(el => (el.className||'').toString().slice(0,60) + ' => ' + (el.innerText||'').replace(/\\n/g,' ').slice(0,40));
  return JSON.stringify({cls:[...cls], stats: stats.slice(-8)});
})()"""
print(str(tab.js(js))[:1400])
