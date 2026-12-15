import json, pathlib, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
q = json.loads(pathlib.Path('dzen-manual/queue.json').read_text(encoding='utf-8'))
pub = json.loads(pathlib.Path('dzen-manual/published.json').read_text(encoding='utf-8')) if pathlib.Path('dzen-manual/published.json').exists() else []
pubs = set()
if isinstance(pub, list):
    for x in pub:
        if isinstance(x, dict) and x.get('pubid'): pubs.add(x['pubid'])
elif isinstance(pub, dict):
    pubs = set(pub.keys())
slugs = ['prazdnik-bez-stressa','kak-sostavit-novogodnee-menu','novogodnie-slasti-na-stol','zakupka-k-novomu-godu-2027','pirog-k-novogodu-recept','kak-vybrat-rybu-k-novomu-godu','novogodnie-igry-2026','podarki-kollegam-bjudzhet','podarki-bez-pereplaty','novogodnij-bjudzhet-instrukciya','novogodnie-girlyandy-bez-pozhara','girlyanda-proverka-2027-zametka','pirog-k-novomu-godu-recept']
by = {}
for r in q:
    by.setdefault(r.get('slug'), []).append(r)
for s in slugs:
    rows = by.get(s)
    if not rows:
        print(s, '— НЕТ в очереди'); continue
    for r in rows:
        pid = r.get('pubid')
        st = 'опубликовано' if pid in pubs else ('исключено' if r.get('status')=='deleted' else 'в очереди')
        print('%-38s %s %s' % (s, pid, st))
