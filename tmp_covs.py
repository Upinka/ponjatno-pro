import subprocess, sys, pathlib, re
sys.path.insert(0,'scripts'); sys.path.insert(0,'.'); sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import build
arts = [a for a in build.load_articles() if re.search(r"новогод|новый год|ёлк|елк|подарк|празднич|каникул|оливье", (a.title + ' ' + (a.description or '')).lower())]
print('новогодних статей:', len(arts))
for a in arts:
    r = subprocess.run([sys.executable, 'scripts/make_cover.py', '--slug', a.slug], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(' ', a.slug, '|', (r.stdout or '').strip().splitlines()[-1][:80] if r.stdout else (r.stderr or '')[:80])
