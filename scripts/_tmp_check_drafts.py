# -*- coding: utf-8 -*-
import sys, json
sys.path.insert(0, 'scripts')
import cdp
import dzen_queue as dq

t = dq.tab()
ids = ['6b2a375d37dd18573f443a0f', '6b2a3878e8d880407359aa1d', '6b2a37cadf70010ccadf142e',
       '6b2a37cc15365648fa1a7b8a', '6b2a37cadf70010ccadf142c', '6b2a34a7736bc552ad9528bd',
       '6b2a34f615365648fa1a682d', '6b2a34f715365648fa1a6838', '6b2a3935cfab582458c21aca']
for pid in ids:
    c = dq.card(t, pid)
    if not c:
        print(pid, 'NO CARD')
        continue
    print(pid[:10], '|', (c.get('title') or '')[:46], '| status', c.get('status'), '| chars', c.get('chars'), '| cover', (c.get('cover_id') or '')[:8], '| draft_status', c.get('draft_status'), '| has_published', c.get('has_published'))
print('--- queue tail')
q = json.load(open('dzen-manual/queue.json', encoding='utf-8'))
print('len', len(q))
for i, r in enumerate(q[-10:]):
    print(len(q)-10+i, r.get('pubid','')[:10], r.get('slug'), r.get('status'), r.get('slot'))
