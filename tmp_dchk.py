import sys, json, pathlib, re
sys.path.insert(0,'scripts'); sys.path.insert(0,'.'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import cdp, dzen_publish_api as m
from collections import Counter
q = json.loads(pathlib.Path('dzen-manual/queue.json').read_text(encoding='utf-8'))
today_slugs = set()
for p in pathlib.Path('content').rglob('*.md'):
    t = p.read_text(encoding='utf-8', errors='replace')
    mm = re.search(r'^date:\s*(\S+)', t, re.M)
    if mm and mm.group(1).startswith('2026-12-16'): today_slugs.add(p.stem)
rows = [r for r in q if r.get('slug') in today_slugs]
print('строк очереди за 16.12:', len(rows))
pages=[t for t in cdp.tabs() if t.get('type')=='page' and 'dzen.ru' in (t.get('url') or '')]
tab = cdp.Tab(pages[0]['webSocketDebuggerUrl'])
ok_img = 0; no_img = 0; no_cover = 0; details = []
for r in rows:
    pubid = r.get('pubid') or ''
    pub, res, kind = m.get_publication(tab, pubid)
    cs = (((pub or {}).get('content') or {}).get('articleContent') or {}).get('contentState')
    try: state = json.loads(cs or '{}')
    except Exception: state = {}
    n_img = sum(1 for b in (state.get('blocks') or []) if b.get('type') == 'atomic:image')
    prev = ((pub or {}).get('content') or {}).get('preview') or {}
    cover = bool((prev.get('image') or {}).get('id'))
    if n_img >= 1: ok_img += 1
    else: no_img += 1; details.append((r.get('slug'), 'нет картинок'))
    if not cover: no_cover += 1; details.append((r.get('slug'), 'нет обложки'))
print('с картинкой в теле:', ok_img, '| без:', no_img, '| без обложки:', no_cover)
for d in details[:10]: print('  ', d)
