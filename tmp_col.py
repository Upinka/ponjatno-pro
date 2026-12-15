import sys, json
sys.path.insert(0,'scripts'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
t = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
t.goto('https://dzen.ru/profile/editor/ponjatno-pro.ru/publications', wait=6)
js = """(async () => {
  const r = await fetch('/editor-api/v3/publications?publisherId=6b03b148397a0d2ee6fd26d9&state=published&limit=5', {credentials:'include'});
  const txt = await r.text();
  let keys=[], first='';
  try { const d = JSON.parse(txt); keys = Object.keys(d); const arr = d.publications||[]; first = arr.length ? JSON.stringify(Object.keys(arr[0])).slice(0,300) : 'пусто'; } catch(e) {}
  return JSON.stringify({status:r.status, len:txt.length, keys, first, head:txt.slice(0,200)});
})()"""
print(str(t.js(js))[:900])
