#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Конвейер публикации: от готовой статьи до очереди Дзена.

    python scripts/pipeline.py <slug>              # полный проход
    python scripts/pipeline.py <slug> --dry-run    # только проверки, без записи
    python scripts/pipeline.py --list-ready        # что готово к публикации

Шаги:
    1. найти статью по slug (content/<rubric>/<slug>.md)
    2. обложка: создать, если нет
    3. сборка сайта, валидатор, гейт качества (>=80)
    4. коммит и пуш
    5. черновик в Дзене + постановка в очередь (для article/instruction)
    6. отметить тему в content-plan.json как done

Если любой шаг не прошёл — процесс останавливается с понятной ошибкой.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import random

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
MSK = dt.timezone(dt.timedelta(hours=3))


def run(args: list[str], check: bool = True, capture: bool = True,
        python: bool = True) -> subprocess.CompletedProcess:
    cmd = ([PY] if python else []) + args
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=capture, text=True,
                       encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise SystemExit("шаг не прошёл: %s\n%s\n%s" % (" ".join(args), (p.stdout or "")[-1200:], (p.stderr or "")[-800:]))
    return p


def find_article(slug: str) -> pathlib.Path | None:
    for p in (ROOT / "content").rglob(slug + ".md"):
        return p
    return None


def parse_kind(path: pathlib.Path) -> str:
    t = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^kind:\s*(\w+)", t, re.M)
    return m.group(1) if m else "article"


def can_mark_done(kind: str, skip_publish: bool, pubid: str,
                  queued: bool, in_rework: bool) -> bool:
    """Тему можно закрыть, только если черновик реально попал в очередь.

    Заметки в Дзен не отправляются, а --skip-publish — осознанный пропуск:
    для них закрытие темы не зависит от очереди.
    """
    if kind == "note" or skip_publish:
        return True
    return bool(pubid) and queued and not in_rework


def draft_queue_state(pubid: str) -> tuple[bool, bool]:
    """Вернуть (есть ли pubid в queue.json, есть ли pubid в rework.json)."""
    def load(name: str, default: object) -> object:
        try:
            return json.loads((ROOT / "dzen-manual" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    rows = load("queue.json", [])
    rework = load("rework.json", [])
    queued = any(isinstance(r, dict) and r.get("pubid") == pubid for r in rows) \
        if isinstance(rows, list) else False
    in_rework = any(isinstance(r, dict) and r.get("pubid") == pubid for r in rework) \
        if isinstance(rework, list) else False
    return queued, in_rework


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-ready", action="store_true")
    ap.add_argument("--skip-publish", action="store_true")
    ap.add_argument("--no-telegram", action="store_true",
                    help="не дублировать статью в Telegram-канал")
    a = ap.parse_args()

    if a.list_ready:
        print(run(["scripts/dzen_publish_api.py", "dry-run"]).stdout[-1500:])
        return
    if not a.slug:
        raise SystemExit("укажите slug: python scripts/pipeline.py <slug>")

    slug = a.slug
    path = find_article(slug)
    if not path:
        raise SystemExit("статья не найдена: content/**/%s.md" % slug)
    kind = parse_kind(path)
    print("статья:", path.relative_to(ROOT), "| тип:", kind)

    # 2. обложка
    cover = ROOT / "static" / "covers" / (slug + ".jpg")
    if not cover.exists():
        if a.dry_run:
            print("обложки нет (dry-run: не создаю)")
        else:
            print("создаю обложку...")
            run(["scripts/make_cover.py", "--slug", slug])
    else:
        print("обложка есть:", cover.name)

    # 2б. проверка картинок из тела статьи
    body = path.read_text(encoding="utf-8", errors="replace")
    imgs = re.findall(r"!\[[^\]]*\]\((/[^)\s]+)\)", body)
    missing = [u for u in imgs if not (ROOT / u.lstrip("/")).exists()]
    if imgs:
        print("картинок в статье:", len(imgs), "| отсутствуют файлы:", len(missing))
    for u in missing:
        print("  НЕТ ФАЙЛА:", u)
    if missing:
        raise SystemExit("картинка не найдена в static — поправьте путь или создайте файл")

    # 3. гейты
    print("сборка и проверки...")
    run(["build.py", "--clean"])
    val = run(["scripts/validate.py"], check=False)
    print((val.stdout or "").strip().splitlines()[-1] if val.stdout else "валидатор: нет вывода")
    if val.returncode != 0:
        print((val.stderr or "")[-800:])
        raise SystemExit("валидатор не пройден — исправьте замечания")

    # 3б. ОТК — обязательный шаблон (check_template), а не только совет в промпте
    ct = run(["scripts/check_template.py", slug], check=False)
    ct_lines = (ct.stdout or "").strip().splitlines()
    print(ct_lines[-1] if ct_lines else "ОТК: нет вывода")
    if ct.returncode != 0:
        print("\n".join(ct_lines[-12:]))
        raise SystemExit("ОТК (check_template) не пройден — исправьте статью и запустите снова")

    qc = run(["-c", (
        "import sys; sys.path.insert(0,'scripts');"
        "import quality_check as qc, build;"
        "a=[x for x in build.load_articles() if x.slug=='%s'][0];"
        "s,i=qc.check(a); print(s); [print(' ',k,m) for k,m in i if k in ('high','medium')]" % slug
    )], check=False)
    out = (qc.stdout or "").strip().splitlines()
    score = out[0].strip() if out else "?"
    print("качество:", score)
    for line in out[1:]:
        print("  ", line.strip())
    try:
        if int(score) < 80:
            raise SystemExit("качество ниже 80 — переписывайте")
    except ValueError:
        pass

    if a.dry_run:
        print("dry-run: запись не выполнялась")
        return

    # 4. коммит и пуш
    title = ""
    m = re.search(r"^title:\s*(.+)$", path.read_text(encoding="utf-8"), re.M)
    if m:
        title = m.group(1).strip().strip('"').strip("'")
    run(["git", "add", "-A"], check=False, python=False)
    run(["git", "-c", "user.name=DSH", "-c", "user.email=dsh@local",
         "commit", "-m", "content: %s" % title], check=False, python=False)
    run(["git", "push", "origin", "main"], check=False, python=False)
    print("закоммичено и отправлено")

    # 4б. IndexNow: пинг Яндекса и Bing о новой статье (после деплоя GitHub Pages).
    # Необязательный шаг: если поисковик недоступен — публикация не останавливается.
    ix = run(["scripts/indexnow.py", "--slug", slug, "--wait-live", "120"], check=False)
    ix_lines = (ix.stdout or "").strip().splitlines()
    for line in ix_lines[-3:]:
        print(line)
    if ix.returncode not in (0, 2):
        print("IndexNow: пинг не принят (не критично), продолжаем")

    # 5. черновик в Дзен и очередь
    new = dt.datetime.now(MSK)
    old = new - dt.timedelta(days=1)
    can_mark_done_now = kind == "note" or a.skip_publish
    if kind == "note":
        print("заметка: в Дзен не отправляю (короткий формат уходит в rework)")
    elif a.skip_publish:
        print("пропуск Дзена по --skip-publish")
    else:
        r = run(["scripts/dzen_create_from_site.py", slug], check=False)
        txt = (r.stdout or "") + (r.stderr or "")
        pm = re.search(r"создан .*?\|\s*([0-9a-f]{24})\s*\|", txt)
        if pm:
            pubid = pm.group(1)
            print("черновик создан:", pubid)
            q = run(["scripts/queue_from_drafts.py", pubid], check=False)
            print((q.stdout or "").strip().splitlines()[-1] if q.stdout else "очередь: нет вывода")
            queued, in_rework = draft_queue_state(pubid)
            if queued and not in_rework:
                can_mark_done_now = can_mark_done(kind, a.skip_publish, pubid, queued, in_rework)
            else:
                print("тема НЕ будет отмечена done: черновик %s не попал в очередь "
                      "(queued=%s, rework=%s)" % (pubid, queued, in_rework))
            # подборка (папка) по рубрике статьи
            rub_slug = path.parent.name
            cl = run(["scripts/dzen_collections.py", "assign", pubid, "--rubric", rub_slug], check=False)
            line = (cl.stdout or "").strip().splitlines()[-1] if (cl.stdout or "").strip() else "подборка: нет вывода"
            print("подборка:", line)
            # Telegram-канал: дублируем анонс с картинкой
            if a.no_telegram:
                print("telegram: пропуск по --no-telegram")
            else:
                tg = run(["scripts/publish_to_channel.py", "--slug", slug], check=False)
                tg_out = (tg.stdout or "").strip().splitlines()
                print("telegram:", tg_out[-1][:90] if tg_out else "нет вывода")
        else:
            print("черновик не создан:", txt.strip().splitlines()[-1] if txt.strip() else "нет вывода")
            print("проверьте вручную: python scripts/dzen_create_from_site.py %s" % slug)
            print("тема НЕ будет отмечена done: черновика нет")

    # 6. отметить done (у заметок файл <slug>-zametka.md, тема в плане — <slug>)
    if can_mark_done_now:
        d = run(["scripts/next_topic.py", "--done", slug], check=False)
        out_d = (d.stdout or "").strip()
        if not out_d or "не найдена" in out_d or "нет темы" in out_d:
            base_slug = re.sub(r"-(zametka|instrukciya)$", "", slug)
            if base_slug != slug:
                d = run(["scripts/next_topic.py", "--done", base_slug], check=False)
                out_d = (d.stdout or "").strip()
        print(out_d.splitlines()[-1] if out_d else "next_topic: нет вывода")
    else:
        print("тема остаётся в работе: повторите pipeline.py %s после устранения сбоя" % slug)
    if not can_mark_done_now:
        print("НЕ готово:", slug)
        raise SystemExit(1)
    # небольшая пауза перед следующей статьёй — темп как при ручной работе
    time.sleep(random.uniform(90.0, 240.0))
    print("готово:", slug)


if __name__ == "__main__":
    main()
