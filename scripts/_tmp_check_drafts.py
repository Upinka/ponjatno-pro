# -*- coding: utf-8 -*-
import sys, json
sys.path.insert(0, 'scripts')
import cdp
import dzen_queue as dq

t = dq.tab()
for pid in ['6b2a3878e8d880407359aa1d', '6b2a37cadf70010ccadf142c', '6b2a37cc15365648fa1a7b8a']:
    c = dq.card(t, pid)
    if not c:
        print(pid, 'NO CARD'); continue
    print('====', pid)
    print('title:', c.get('title'))
    print('chars:', c.get('chars'), 'cover_id:', c.get('cover_id'), 'cover_name:', c.get('cover_name'))
    print('tags:', c.get('tags'))
    print('status:', c.get('status'), c.get('draft_status'), 'blocks:', c.get('blocks'))
    print('text head:', (c.get('text') or '')[:160].replace('\n', ' '))
    print('text tail:', (c.get('text') or '')[-160:].replace('\n', ' '))
