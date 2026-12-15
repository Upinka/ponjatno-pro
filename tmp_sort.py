import sys, json, pathlib
sys.path.insert(0,'scripts'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import dzen_collections as dc
t = dc.get_tab(); dc.ensure_token(t)
suites = dc.list_suites(t)
by_name = {dc.norm(s.get('name')): s for s in suites}
q = json.loads(pathlib.Path('dzen-manual/queue.json').read_text(encoding='utf-8'))
rub = {}
for p in pathlib.Path('content').rglob('*.md'):
    rub[p.stem] = p.parent.name
added = already = err = skip = 0
for r in q:
    pubid = r.get('pubid') or ''
    slug = r.get('slug') or ''
    rubric = r.get('rubric') or rub.get(slug)
    if not pubid or not rubric or rubric not in dc.RUBRICS:
        skip += 1; continue
    name = dc.RUBRICS[rubric][0]
    suite = by_name.get(dc.norm(name))
    if not suite:
        skip += 1; continue
    good, note = dc.add_to_suite(t, suite, pubid)
    if good and note:
        already += 1
    elif good:
        added += 1
    else:
        err += 1
    if (added + already + err) % 20 == 0:
        print('...', added, already, err)
print('разложено:', added, '| уже было:', already, '| ошибок:', err, '| пропущено:', skip)
