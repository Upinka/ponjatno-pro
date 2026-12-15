import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
print(str(tab.js("""(() => {
  const el = [...document.querySelectorAll('*')].find(x => x.children.length===0 && (x.innerText||'').trim()==='30 дней');
  if (!el) return 'нет селектора';
  el.click();
  return 'кликнут';
})()"""))[:80])
time.sleep(2)
print(str(tab.js("""(() => JSON.stringify([...document.querySelectorAll('*')].filter(x=>x.children.length===0).map(x=>(x.innerText||'').trim()).filter(t=>/дн|мес|год|всё время/i.test(t) && t.length<25).slice(0,12)))()"""))[:500])
