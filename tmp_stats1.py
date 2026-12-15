import sys, json
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
print('вкладок Дзена:', len(pages))
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.goto('https://dzen.ru/profile/editor/ponjatno-pro.ru/publications', wait=7)
js = """(() => {
  const out = performance.getEntriesByType('resource').map(e => e.name)
    .filter(n => /stat|metric|publication|editor-api|publisher/i.test(n));
  return JSON.stringify(out.slice(-25));
})()"""
print(str(tab.js(js))[:1500])
