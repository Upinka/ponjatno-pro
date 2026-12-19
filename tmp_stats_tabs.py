import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0,'scripts')
import cdp
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
print('вкладок Дзена:', len(pages))
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
tab.goto('https://dzen.ru/profile/editor/id/6b03b148397a0d2ee6fd26d9/publications-stat', wait=8)
for name in ('Подписчики','Публикации','Почасовая статистика','Доход','Аудитория'):
    ok = tab.js("""(() => { const el=[...document.querySelectorAll('*')].find(x => x.children.length===0 && (x.innerText||'').trim()==='%s'); if(el){el.click(); return true;} return false; })()""" % name)
    time.sleep(4)
    txt = tab.js("(document.body.innerText||'').slice(0,2500)")
    print('\n===== %s (клик: %s) =====' % (name, ok))
    print(str(txt)[:1800].replace('\n\n','\n'))
