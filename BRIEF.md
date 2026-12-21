# BRIEF — тезисный кэш «Понятно про»

Обновлён: 22.12.2026. Читай этот файл первым; детали открывай только по нужному пункту.
Полные правила и структура — по ссылкам ниже, целиком их читать не нужно.

## Проект в двух строках

- Сайт https://ponjatno-pro.ru (GitHub Pages, сборка `build.py`, 243 статьи), Дзен
  https://dzen.ru/ponjatno-pro.ru, Telegram @ponjatnopro. Отчёты — в чат 1130324960.
- Папка: `F:\ProjectDeepSeek\dzen-portal`; Python:
  `C:\Users\Сашка\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`.
- В каждом pwsh: `$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")`.

## Когда что нужно → откуда взять

| Нужно | Где смотреть (и только это) |
|---|---|
| Правила статей, Дзен-карточка, реклама | `EDITORIAL.md` §18 (новости), §19 (карточка), §20 (новости Дзена), §21 (реклама) |
| Что где лежит, структура репозитория | `PROJECT-STRUCTURE.md` (блок «Актуально» — авто) |
| Тон, объёмы, рубрики, заголовки | `CONTENT.md` |
| Продвижение, площадки | `PROMOTION.md` |
| Проверка статьи | `python scripts\check_template.py <slug>` |
| Публикация на сайт/Дзен | `python scripts\pipeline.py <slug>`; сайт: `python build.py --clean` + `python scripts\validate.py` |
| Очередь Дзена, слоты, капча | `dzen-manual\queue.json`, `slots.json`, `captcha_state.json`, `logs/publish.log` |
| Статистика Дзена | `python scripts\dzen_daily_stats.py`; отчёты — `analytics\reports\` |
| Реклама: Admitad, erid, доход | `ads\ADS-AGENT.md`, `ads\ads-agent.config.json`, `ads\ads-agent.config.json`, `ads\creatives.json`, `ads\income-goals.json`, `ads\admitad-status.json` |
| Каталог партнёрок | `ads\affiliate-programs.md`; Т-Бизнес — `ads\tbank-request.md`, `ads\tbank-ad-template.md` |
| Реклама: правила | `EDITORIAL.md` §21 |
| Цели дохода | `ads\income-goals.json` (этап 0 — done, этап 1 — in_progress: 1 000 ₽ до 31.03.2027) |

## Текущее состояние (22.12.2026)

- Реклама: 7 erid в ОРД Admitad (creatives 75922–75924, 75926–75929) и 7 блоков на сайте:
  Контур Эльба → `kak-otkryt-ip-i-ne-popast-na-shtrafy`, `ip-ili-samozanyatyj-2027`;
  Provod AI → `gigachat-4-37b-lokalno`, `gigachat-4-avtonomnye-zadachi`;
  Kaspersky → `noutbuk-dlja-uchyoby`; REG.RU → `kak-otkryt-samozanyatost-2027`;
  Шефмаркет → `kak-ne-pereplachivat-za-dostavku-edy`.
  Все с «Реклама.» + рекламодатель + ИНН + erid; детали — `ads/creatives.json`.
- Admitad: 5 active (Контур Эльба, REG.RU, Kaspersky, Provod AI, Шефмаркет),
  11 на модерации, 0 отказов. Доход — 0 ₽.
- Индексация (22.12): сайт добавлен и подтверждён в Яндекс.Вебмастере (метатег в
  `site.config.json`), `sitemap.xml` отправлен (в очереди), 150 URL отправлены на
  переобход (квота на 22.12 исчерпана). IndexNow-ключ — `static/root/7c4e9a2d5b1f4e86a3d6c9b0f2e7a518.txt`;
  POST `yandex.com/indexnow` на 252 URL → HTTP 200 (ключ подтверждён; `api.indexnow.org` тоже 200).
  Проверка страницы в Вебмастере: homepage и `kak-otkryt-samozanyatost-2027` есть в базе Яндекса (версия 14.12.2026).
  IndexNow автоматизирован: `scripts/indexnow.py` (`--slug`, `--url`, `--all`, `--wait-live`);
  `scripts/pipeline.py` после пуша сам пингует новую статью (ждёт деплой до 120 с).
  Sitemap в «Очереди на обработку» (22.12.2026), ошибок нет; Вебмастер предупреждает, что
  инструмент Sitemap временно не показывает статус — повторно отправлять не нужно.
  Вебмастер-кабинет открыт в Chrome-вкладке.
- Метрика↔Вебмастер (22.12): счётчик 114538214 привязан к сайту (статус «Связан с сайтом в
  Вебмастере»). Владелец счётчика — аккаунт Яндекса rabota-frilance; сайт в Вебмастере —
  vovk.saneck. Смена аккаунта в Метрике переключает и Вебмастер (общий Яндекс ID): вернуться —
  https://passport.yandex.ru/auth/list → выбрать vovk.saneck. «Обход по счётчикам»
  (indexing/crawl-metrika) пока выключен: Вебмастер пишет «инструмент временно недоступен»,
  переключатель disabled. Статистика запросов (efficiency/statistics): 0 показов / 0 кликов.
  Страницы в поиске (indexing/searchable): «Нет изменений в индексировании страниц».
- Дзен→сайт (22.12): в новых Дзен-статьях блок «Читайте также» ведёт на ponjatno-pro.ru через
  dzen.ru/away?to=... (проверено на «Налоги с 2027…» — ссылки живые); 28 черновиков содержат
  «Читайте также», в старых статьях (напр. ayG0ZuF3kmo1nJ6n, ayG0AEbcCVXQkcUN) ссылок нет.
  Описание Дзен-канала обновлено: «Разборы с цифрами и таблицами: ponjatno-pro.ru — ЖКХ,
  налоги, работа, дом и техника. Без воды и обещаний лёгких денег.» (URL виден до обрезки).
- Трафик (Метрика, 22.12): 30 дн. 368 pv / 310 users, но из них люди — 136 pv / 78 users /
  96 визитов, роботы 232; за 7 дн. (15–22.12) люди — 18 pv / 11 users. Фильтр
  `isRobot=='No'` с разбивкой по `startURLPath` отдаёт 0 строк (особенность Метрики) —
  долю людей смотреть через dimension `ym:s:isRobot`; `analytics.py` поэтому даёт
  пустой отчёт. Источники 30 дн. (без фильтра): Direct 210, Рекомендации 118,
  Internal 32, Search 8. Дзен: 14 мин просмотра подписчиков за 30 дн. (нужно 30 ч).
- В «Новостях» рекламы нет (запрещено Дзеном и §21).
- Расписание: 05:00 новости; 07:30 блок; 10:00 отчёт; 10:05 статистика; 10:25 NY-подборка;
  11:00 инструкция; 17:00 вечерний; каждые 4 ч площадки; пн 10:15 агент по рекламе;
  пн 09:55 монетизация; пн/чт 08:00 тренды.
- Капча Дзена: при появлении публикатор ждёт подтверждения владельца (RustDesk/Chrome).

## Как экономить контекст (правила для агента)

1. Сначала `BRIEF.md` → потом точечно: `grep` по `EDITORIAL.md`/`scripts`, а не чтение целиком.
2. В pwsh — только хвост/итог: `| Select-Object -Last N`, `--json`, `-First 1`; большие файлы — `read` с offset/limit.
3. Не пересказывать уже сделанное в ответе; ссылки — на файлы/коммиты.
4. Раз в длинную сессию — `/compact` (или ждать авто-сжатие: включено, ~63 тыс. токенов).
5. Большие выводы инструментов сжимает плагин save-token: если нужна деталь — `save_token_expand <id>`.
6. Перед новой темой — свежий взгляд: открыть `BRIEF.md`, затем нужный раздел.

## Ключевые цифры и адреса (чтобы не искать заново)

- Сайт: `https://ponjatno-pro.ru`; sitemap/feed — из `build.py`; `/redakciya/` — выходные данные.
- Дзен: `dzen.ru/ponjatno-pro.ru`; редактор: `dzen.ru/profile/editor/ponjatno-pro.ru`.
- Admitad: website_id 3040492, adspaceId `3731aca8-18bb-4e27-be95-6e82f062f936`.
- Метрика: `analytics/`; статистика Дзена: `analytics/reports/YYYY-MM-DD.xlsx`.
- Git-коммит: `git -c user.name="DSH" -c user.email="dsh@local" commit -q -m "..."`; push origin main.
- Деплой GitHub Pages ~45–60 с; проверять живой URL после push.
