import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const heads = [...document.querySelectorAll('*')]
    .filter(el => el.children.length === 0 && /^(Показы|Открытия|Дочитывания и просмотры|Комментарии|Лайки)$/.test((el.innerText||'').trim()))
    .map(el => ({t:(el.innerText||'').trim(), x: Math.round(el.getBoundingClientRect().left), y: Math.round(el.getBoundingClientRect().top)}));
  const rows = [...document.querySelectorAll('[role=row], tr, [class*=row]')]
    .filter(r => r.querySelector('h2'));
  const r0 = rows[0];
  const vals = [];
  if (r0) for (const el of r0.querySelectorAll('*')) {
    const tx = (el.innerText||'').trim();
    if (el.children.length === 0 && /^\\d[\\d\\s]*$/.test(tx)) {
      const b = el.getBoundingClientRect();
      vals.push({tx, x: Math.round(b.left), y: Math.round(b.top), cls: (el.className||'').toString().slice(0,50)});
    }
  }
  const buttons = [...document.querySelectorAll('button, [role=button]')].map(b => (b.innerText||'').trim()).filter(t => t && /показать|ещё|загруз/i.test(t));
  const scrollers = [...document.querySelectorAll('*')].filter(el => el.scrollHeight > el.clientHeight + 200).map(el => (el.className||'').toString().slice(0,40) + ':' + el.scrollHeight).slice(0,5);
  return JSON.stringify({heads: heads.slice(0,10), vals: vals.slice(0,10), title: r0 ? (r0.innerText||'').split('\\n')[0] : '', buttons, scrollers});
})()"""
print(str(tab.js(js))[:2200])
