import sys, json, pathlib
sys.path.insert(0,'scripts'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import dzen_collections as dc
t = dc.get_tab(); dc.ensure_token(t)
suites = dc.list_suites(t)
names = {dc.norm(s.get('name')): s for s in suites}
if 'новый год' not in names:
    import subprocess
    r = subprocess.run([sys.executable, 'scripts/dzen_collections.py', 'create', 'Новый год', '--rubric', 'novyj-god', '--desc', 'Новогодние траты, подарки, стол, ёлки и каникулы: как встретить праздник без лишних расходов и проблем.'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print((r.stdout or '')[-400:], (r.stderr or '')[-200:])
    suites = dc.list_suites(t)
    names = {dc.norm(s.get('name')): s for s in suites}
suite = names.get(dc.norm('Новый год'))
print('подборка:', suite.get('suiteId') if suite else 'НЕТ')
q = json.loads(pathlib.Path('dzen-manual/queue.json').read_text(encoding='utf-8'))
slugs = ['prazdnik-bez-stressa','kak-sostavit-novogodnee-menu','novogodnie-slasti-na-stol','zakupka-k-novomu-godu-2027','pirog-k-novomu-godu-recept','kak-vybrat-rybu-k-novomu-godu','novogodnie-igry-2026','podarki-kollegam-bjudzhet','podarki-bez-pereplaty','novogodnij-bjudzhet-instrukciya','novogodnie-girlyandy-bez-pozhara','girlyanda-proverka-2027-zametka']
by = {r.get('slug'): r.get('pubid') for r in q}
added = already = err = 0
for s in slugs:
    pub = by.get(s)
    if not pub:
        print('нет pubid:', s); continue
    good, note = dc.add_to_suite(t, suite, pub)
    if good and note: already += 1
    elif good: added += 1; print('+', s)
    else: err += 1
print('итог: добавлено', added, '| уже было', already, '| ошибок', err)
