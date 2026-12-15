import sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const card = [...document.querySelectorAll('tr, [role=row]')].find(r => /Сантехник/.test(r.innerText||''));
  if (!card) return 'нет карточки';
  return card.outerHTML.replace(/</g,'\\n<').slice(0, 1600);
})()"""
print(str(tab.js(js))[:1700])
