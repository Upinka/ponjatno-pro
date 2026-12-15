import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const cards = [...document.querySelectorAll('tr, [role=row], [class*=row]')]
    .filter(r => (r.innerText||'').length > 40 && /\\d{1,2}\\s+(янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)/.test(r.innerText||''));
  const out = [];
  for (const c of cards.slice(0,8)) {
    const title = (c.innerText||'').split('\\n')[0].trim().slice(0,60);
    const nums = [...c.querySelectorAll('*')]
      .filter(el => el.children.length === 0 && /^\\d[\\d\\s]{0,8}$/.test((el.innerText||'').trim()))
      .map(el => (el.innerText||'').replace(/\\s+/g,''));
    out.push({title, nums});
  }
  return JSON.stringify(out);
})()"""
print(str(tab.js(js))[:1500])
