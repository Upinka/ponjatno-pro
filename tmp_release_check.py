# -*- coding: utf-8 -*-
import json
from pathlib import Path
root=Path(__file__).resolve().parent
slugs=['zhilishhnye-sberezheniya-2027-zametka','31-dekabrya-na-rabote','rabota-v-novogodnie-prazdniki-oplata','detskij-novogodnij-stol','novyj-god-s-pitomcem','podarki-detyam-2027']
pubids=['6b2f4acee482826bf470095e','6b2f52a31d09c17fdedc2d6b','6b2f557bb0407d66f952298b','6b2f5bb7ecbc9a1010d4f1ea','6b2f5fdcc9cc1c167af41785']
def load(fn):
    p=root/fn
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
q=load('dzen-manual/queue.json'); pub=load('dzen-manual/published.json'); dr=load('dzen-manual/drafts.json'); rw=load('dzen-manual/rework.json'); tf=load('dzen-manual/tg_fallback.json'); cp=load('content-plan.json')
print('QUEUE target rows:')
for s in slugs:
    hits=[r for r in q if r.get('slug')==s or r.get('article','').endswith(s+'.md')]
    print(s,'->',[(r.get('pubid'),r.get('title'),r.get('chars'),r.get('rubric'),r.get('priority')) for r in hits] or 'NOT QUEUED')
print('\nPUBLISHED target rows:')
for s in slugs:
    hits=[(k,v) for k,v in pub.items() if isinstance(v,dict) and (v.get('slug')==s or k in pubids)]
    print(s,'->',[(k,v.get('title'),v.get('url'),v.get('published_at')) for k,v in hits] or 'NOT in published.json')
print('\nREWORK target:')
for s in slugs:
    hits=[r for r in rw if r.get('slug')==s]
    print(s,'->',[(r.get('pubid'),r.get('problems')) for r in hits] or 'none')
print('\nDRAFTS target:')
for s in slugs:
    hits=[r for r in dr if r.get('slug')==s or r.get('pubid') in pubids]
    print(s,'->',[(r.get('pubid'),r.get('type'),r.get('chars'),r.get('blocks')) for r in hits] or 'NOT in drafts.json')
print('\nTG_FALLBACK target:')
for s in slugs:
    print(s,'->', tf.get(s,'none'))
print('\nCONTENT PLAN target:')
for s in slugs:
    hits=[t for t in cp['topics'] if t.get('slug')==s]
    print(s,'->',[(t.get('status'),t.get('slot'),t.get('rubric'),t.get('taken_at')) for t in hits] or 'not found')
print('\nstatuses all queue done entries visible?',len(q),'rows; first row keys',list(q[0].keys()))
# schema of tg_fallback newest entries
items=sorted(tf.items(),key=lambda kv: kv[1].get('at','') if isinstance(kv[1],dict) else '')
print('TG fallback latest:',items[-3:])
