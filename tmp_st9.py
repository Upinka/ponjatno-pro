import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.goto('https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/publications-stat', wait=8)
tab.js("""(() => { const el=[...document.querySelectorAll('*')].find(x => x.children.length===0 && (x.innerText||'').trim()==='Публикации'); if(el){el.click(); return true;} return false; })()""")
time.sleep(5)
info = tab.js("""(() => {
  const sc = [...document.querySelectorAll('*')].filter(el => el.scrollHeight > el.clientHeight + 100)
    .map(el => ({cls:(el.className||'').toString().slice(0,50), sh:el.scrollHeight, ch:el.clientHeight, sy:el.scrollTop, tag:el.tagName}));
  return JSON.stringify(sc.slice(0,10));
})()""")
print('scrollables:', str(info)[:900])
for cls in ('window', 'inner'):
    pass
# прокрутка окна с ожиданием
for i in range(6):
    tab.js("window.scrollBy(0, 1500); true")
    time.sleep(2.0)
    n = tab.js("[...document.querySelectorAll('tr')].filter(r=>/Опубликовано/.test(r.innerText||'')).length")
    print('после окна', i+1, 'строк:', n)
