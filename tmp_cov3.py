import subprocess, sys, re
sys.path.insert(0,'scripts'); sys.path.insert(0,'.'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import build
arts = [a for a in build.load_articles() if re.search(r"новогод|новый год|ёлк|елк|подарк|празднич|каникул", (a.title).lower())]
arts += [a for a in build.load_articles() if a.slug in ('kak-sostavit-novogodnee-menu','novogodnie-slasti-na-stol')]
seen=set()
for a in arts:
    if a.slug in seen: continue
    seen.add(a.slug)
    subprocess.run([sys.executable, 'scripts/make_cover.py', '--slug', a.slug], capture_output=True, text=True, encoding='utf-8', errors='replace')
# вернуть обычный стиль ошибочно попавшим
for slug in ('kak-ne-poteryat-dengi-na-investiciyah',):
    a=[x for x in build.load_articles() if x.slug==slug]
    if a:
        subprocess.run([sys.executable, 'scripts/make_cover.py', a[0].rubric, a[0].cover], capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('возвращён обычный стиль:', slug)
print('перегенерено обложек:', len(seen))
