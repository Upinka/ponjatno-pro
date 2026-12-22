# -*- coding: utf-8 -*-
"""Fix the queue mapping after the 11:45 draft collision: pubid 6b2a3878 is the
New Year article draft (not perevody). Reassign row 214 to the New Year article
and add a row for perevody using its actual draft 6b2a37cadf70010ccadf142c."""
import json, pathlib, shutil, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
Q = ROOT / 'dzen-manual' / 'queue.json'
bak = pathlib.Path(r'C:\Users\Сашка\AppData\Local\Temp\queue_backup_1207.json')
shutil.copy2(Q, bak)
q = json.loads(Q.read_text(encoding='utf-8'))
print('rows before:', len(q))

NY_PUB = '6b2a3878e8d880407359aa1d'
PER_PUB = '6b2a37cadf70010ccadf142c'
idx = None
for i, r in enumerate(q):
    if r.get('pubid') == NY_PUB:
        idx = i
        break
print('row index for NY_PUB:', idx, q[idx].get('slug') if idx is not None else None)
assert idx is not None

old = q[idx]
q[idx] = {
    'pubid': NY_PUB,
    'title': 'Новогодние каникулы 2027: как отдыхаем в январе',
    'chars': 7478,
    'cover_id': '6b2a388f61eb63203fb9c3f0',
    'draft_tags': [],
    'article': 'content\\novosti\\novogodnie-kanikuly-2027-vyhodnye.md',
    'slug': 'novogodnie-kanikuly-2027-vyhodnye',
    'tags': 'новости, Новый год, выходные, отпуск, 2027',
    'cover': 'novogodnie-kanikuly-2027-vyhodnye.jpg',
    'rubric': 'novosti',
    'priority': 0,
}

# perevody row only if not already present with any of its drafts
per_exists = any(r.get('slug') == 'perevody-fizlic-kontrol-fns-2027' for r in q)
print('perevody row exists:', per_exists)
if not per_exists:
    per_row = {
        'pubid': PER_PUB,
        'title': 'Переводы: новый контроль',
        'chars': 9713,
        'cover_id': '6b2a37ca87851a5c7de702c9',
        'draft_tags': [],
        'article': 'content\\rabota-i-dohod\\perevody-fizlic-kontrol-fns-2027.md',
        'slug': 'perevody-fizlic-kontrol-fns-2027',
        'tags': 'переводы, ФНС, налоги, самозанятость',
        'cover': 'perevody-fizlic-kontrol-fns-2027.jpg',
        'rubric': 'rabota-i-dohod',
        'priority': 3,
    }
    q.insert(idx + 1, per_row)
    print('inserted perevody row at', idx + 1)

tmp = Q.with_suffix('.json.tmp')
tmp.write_text(json.dumps(q, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
tmp.replace(Q)
print('rows after:', len(q))
print('new rows 213..216:')
for i in range(213, min(217, len(q))):
    print(i, q[i].get('pubid', '')[:12], q[i].get('slug'), q[i].get('priority'))
