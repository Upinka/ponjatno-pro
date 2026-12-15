import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
# попробуем кликнуть по заголовку колонки «Показы» (сортировка)
r = tab.js("""(() => {
  const h = [...document.querySelectorAll('*')].find(x => x.children.length===0 && (x.innerText||'').trim()==='Показы');
  if (!h) return 'нет заголовка';
  h.click();
  return 'кликнут';
})()""")
print('сортировка:', str(r)[:80])
time.sleep(4)
out = tab.js("""(() => [...document.querySelectorAll('tr')].filter(r=>/Опубликовано/.test(r.innerText||'')).slice(0,5)
  .map(r => { const t = (r.innerText||'').split('\\n').map(s=>s.trim()).filter(Boolean); return t[0].slice(0,50) + ' :: ' + (r.innerText||'').split('Опубликовано').pop().replace(/\\s+/g,' ').slice(0,30); }))()""")
print(str(out)[:800])
