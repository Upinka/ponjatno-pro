import subprocess, sys, pathlib
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
NY = ["prazdnik-bez-stressa","kak-sostavit-novogodnee-menu","novogodnie-slasti-na-stol","zakupka-k-novomu-godu-2027","pirog-k-novomu-godu-recept","kak-vybrat-rybu-k-novomu-godu","novogodnie-igry-2026","podarki-kollegam-bjudzhet","podarki-bez-pereplaty","novogodnij-bjudzhet-instrukciya","novogodnie-girlyandy-bez-pozhara","girlyanda-proverka-2027-zametka","novogodnie-plejlisty-kak-sobrat","vozvrat-novogodnih-podarkov"]
for s in NY:
    p = list(pathlib.Path('content').rglob(s+'.md'))
    if not p: print('нет файла:', s); continue
    r = subprocess.run([sys.executable,'scripts/make_cover.py','--slug',s], capture_output=True, text=True, encoding='utf-8', errors='replace')
    line = (r.stdout or '').strip().splitlines()[-1] if r.stdout else ''
    print('новогодняя:', s, '|', line[-20:] if line else '')
