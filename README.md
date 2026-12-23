# Поиск вакансий, которые можно делать с Claude

Скрипт собирает удалённые вакансии, отсеивает звонки, офис и физическое присутствие, оценивает,
какую часть работы сделает Claude, и сохраняет подходящие в Excel вместе с черновиком отклика.

## Архитектура

```
источники -> уже виденное (SQLite) -> жёсткий фильтр -> полное описание
          -> оценка Claude (или правила) -> Excel / CSV / Telegram -> запись в SQLite
```

| Файл | Назначение |
|---|---|
| `vacancy_parser.py` | весь код |
| `config.yaml` | источники, запросы, фильтры, ваш профиль |
| `.env` | ключи (создаётся из `.env.example`, в git не попадает) |
| `output/` | готовые таблицы |
| `data/seen.sqlite` | просмотренные вакансии |
| `logs/parser.log` | журнал, включая причину отсева каждой вакансии |

## Установка

Нужен Python 3.10 или новее: https://www.python.org/downloads/ (на Windows отметьте «Add Python to PATH»).
Откройте терминал в папке проекта.

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Браузер нужен только для Upwork: `.venv\Scripts\python -m playwright install chromium`
(macOS / Linux: `.venv/bin/python -m playwright install chromium`).

## Первый запуск

Дальше команды для Windows. На macOS и Linux вместо `.venv\Scripts\python` пишите `.venv/bin/python`.

1. Бесплатная проверка без Claude:

   ```powershell
   .venv\Scripts\python vacancy_parser.py --no-ai
   ```

   Таблица появится в папке `output`.

2. Подключите Claude API. Он оплачивается отдельно от подписки Claude:

   ```
   ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
   ```

   Проще всего новичку: создать ключ на https://platform.claude.com/ и вписать его в `.env`.

3. Заполните `profile` в `config.yaml`, чтобы отклики были про вас.

4. Запустите полный вариант. `--reset` нужен один раз, чтобы Claude заново оценил вакансии из пробного запуска:

   ```powershell
   .venv\Scripts\python vacancy_parser.py --reset
   ```

Потом запускайте `vacancy_parser.py` без параметров: придут только новые вакансии.

| Параметр | Действие |
|---|---|
| `--no-ai` | оценка по правилам, без расходов |
| `--source djinni` | только один источник (можно повторять) |
| `--reset` | забыть просмотренные вакансии |
| `--verbose` | показать причину отсева каждой вакансии |

## Источники

| Источник | По умолчанию | Как берутся данные |
|---|---|---|
| Djinni | включён | RSS |
| We Work Remotely | включён | RSS |
| Remotive | включён | открытый API |
| Telegram | включён | веб-версия публичных каналов |
| Freelancehunt | включён | API с `FREELANCEHUNT_TOKEN`, без него страницы сайта |
| Work.ua | включён | страницы сайта |
| Upwork | выключен | Playwright; RSS закрыт с августа 2024 |
| LinkedIn | выключен | гостевые страницы поиска |

Upwork и LinkedIn запрещают автосбор в своих правилах. Не входите там в аккаунт из скрипта: его могут заблокировать.

## Стоимость Claude

Одна вакансия на `claude-opus-5-6` стоит примерно 2-4 цента (это расчёт, а не замер), за запуск их не больше
`max_per_run` (40). Дешевле: уменьшить `max_per_run` или указать другую модель в `ai.model`.

## Telegram

1. Создайте бота у `@BotFather`, вставьте токен в `TELEGRAM_BOT_TOKEN`.
2. Напишите боту любое сообщение, узнайте свой ID у `@userinfobot`, вставьте в `TELEGRAM_CHAT_ID`.
3. В `config.yaml` поставьте `output.telegram: true`.

## Если что-то не так

- **«отказал в доступе (HTTP 403)»**: сайт не пускает ваш адрес. Попробуйте позже или выключите источник.
- **«пусто» каждый раз**: сайт изменил вёрстку, селекторы в функции `fetch_...` надо обновить.
- **Подходящая вакансия не попала**: причина записана в `logs/parser.log`.

## Перед откликом

Прочитайте объявление и черновик: оценка бывает ошибочной. Вакансии, где заказчик запрещает ИИ, скрипт
отсеивает, но формулировку он может и пропустить. Не передавайте Claude данные заказчика, если это запрещает договор.

## Тесты

`python -m pip install pytest`, затем `python -m pytest tests`.
