# -*- coding: utf-8 -*-
import sys, json
sys.path.insert(0, 'scripts')
import cdp

tabs = [p for p in cdp.tabs() if p.get('type') == 'page']
target = [p for p in tabs if 'profile/editor' in p.get('url', '')][0]
t = cdp.Tab(target['webSocketDebuggerUrl'], timeout=40)
js = "JSON.stringify([...document.querySelectorAll('*')].filter(e=>e.children.length===0 && (e.textContent||'').includes('Новогодние каникулы')).map(e=>{let a=e.closest('a'); let c=e.closest('[class]'); return {t:(e.textContent||'').slice(0,90), h:a?a.getAttribute('href'):null, c:c?c.className:null}}))"
raw = t.js(js)
arr = json.loads(raw or '[]')
print('found', len(arr))
for x in arr[:10]:
    print(x)
print('--- переводы')
js2 = "JSON.stringify([...document.querySelectorAll('*')].filter(e=>e.children.length===0 && (e.textContent||'').includes('Переводы: новый')).map(e=>{let a=e.closest('a'); return {t:(e.textContent||'').slice(0,90), h:a?a.getAttribute('href'):null}}))"
print((t.js(js2) or '')[:800])
