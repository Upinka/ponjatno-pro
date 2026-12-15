import sys, json
sys.path.insert(0,'scripts'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import dzen_collections as dc
t = dc.get_tab(); dc.ensure_token(t)
status, data = dc.api_json(t, "GET", "/editor-api/v3/publications?publisherId=%s&state=published&limit=5" % dc.CHANNEL_ID)
print('status:', status, '| keys:', list(data.keys())[:10] if isinstance(data, dict) else type(data))
if isinstance(data, dict):
    pubs = data.get('publications') or []
    print('publications:', len(pubs))
    if pubs: print('fields:', list(pubs[0].keys())[:20])
    print('data head:', json.dumps(data, ensure_ascii=False)[:300])
