import urllib.request
import urllib.parse
import re
import html

for q in ['постоплата', 'парковка', 'парковочная', 'парковок', 'платных парковок']:
    u = 'https://sozd.duma.gov.ru/search?' + urllib.parse.urlencode({'q': q})
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    t = urllib.request.urlopen(r, timeout=30).read().decode('utf-8', 'replace')
    print('QUERY', q, 'len', len(t))
    rows = re.split(r'<div class="o_top" data-law_number=', t)[1:]
    print('rows', len(rows))
    for row in rows:
        num = re.match(r'"([^"]+)"', row).group(1)
        title = re.search(r'<div class="fw500">(.*?)</div>', row, re.S)
        title = ' '.join(html.unescape(re.sub('<[^>]+>', ' ', title.group(1))).split()) if title else ''
        if any(w in title.lower() for w in ['дорожного движения', 'парков', 'постоплат']):
            plain = ' '.join(html.unescape(re.sub('<[^>]+>', ' ', row)).split())
            print(num, title[:500], '||', plain[:500])
