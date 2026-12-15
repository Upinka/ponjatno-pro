#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Дозаливает новогодние статьи в подборку «Новый год» (только опубликованные)."""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dzen_collections as dc

NY = ['prazdnik-bez-stressa', 'kak-sostavit-novogodnee-menu', 'novogodnie-slasti-na-stol', 'zakupka-k-novomu-godu-2027', 'pirog-k-novomu-godu-recept', 'kak-vybrat-rybu-k-novomu-godu', 'novogodnie-igry-2026', 'podarki-kollegam-bjudzhet', 'podarki-bez-pereplaty', 'novogodnij-bjudzhet-instrukciya', 'novogodnie-girlyandy-bez-pozhara', 'girlyanda-proverka-2027-zametka']

def main():
    t = dc.get_tab()
    if not dc.ensure_token(t):
        print('нет csrf-токена'); return 1
    suites = dc.list_suites(t)
    names = {dc.norm(s.get('name')): s for s in suites}
    suite = names.get(dc.norm('Новый год'))
    if not suite:
        print('подборка «Новый год» не найдена'); return 1
    q = json.loads(pathlib.Path('dzen-manual/queue.json').read_text(encoding='utf-8'))
    added = already = errors = 0
    for r in q:
        if r.get('slug') not in NY or not r.get('pubid'):
            continue
        good, note = dc.add_to_suite(t, suite, r['pubid'])
        if good and note: already += 1
        elif good: added += 1; print('+', r['slug'])
        else: errors += 1
    print('Новый год: добавлено %d, уже было %d, не вышло (черновики) %d' % (added, already, errors))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
