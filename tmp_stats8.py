import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const row = [...document.querySelectorAll('[role=row], tr, [class*=row]')].find(r => /Сантехник/.test(r.innerText||''));
  const out = [];
  for (const el of row.querySelectorAll('*')) {
    const tx = (el.innerText||'').trim();
    if (el.children.length === 0 && tx) {
      const b = el.getBoundingClientRect();
      out.push({tx, x: Math.round(b.left), y: Math.round(b.top), cls: (el.className||'').toString().split(' ').filter(c=>/stat|counter|number/i.test(c)).join(',')});
    }
  }
  // попробуем прокрутить внутренний контейнер
  const sc = [...document.querySelectorAll('*')].find(el => el.scrollHeight > el.clientHeight + 300 && el.clientHeight > 400);
  let before = 0, after = 0;
  if (sc) { before = sc.scrollTop; sc.scrollTop = sc.scrollHeight; after = sc.scrollTop; }
  return JSON.stringify({n: out.length, tail: out.slice(-14), scrolled: [before, after], scCls: sc ? (sc.className||'').toString().slice(0,60) : null});
})()"""
print(str(tab.js(js))[:2000])
