import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
js = """(() => {
  const names = performance.getEntriesByType('resource').map(e=>e.name)
    .filter(n => /stat|analit|metric|publication|content-stat|publisher/i.test(n) && !/static|cdn|mc\\.yandex|mc\\.adfox|\\.js|\\.css|\\.woff/.test(n));
  return JSON.stringify([...new Set(names)].slice(-25));
})()"""
print(str(tab.js(js))[:1600])
