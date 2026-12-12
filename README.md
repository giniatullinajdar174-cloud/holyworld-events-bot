# Бот ивентов HolyWorld («Мирный груз»)

Следит за публичным API HolyWorld и показывает/присылает активные ивенты.
Главная цель — не пропустить **Мирный груз** (`id=CARGO`, `rare=PEACEFUL`).

## API

Всё бесплатно и без авторизации: <https://wiki.holyworld.me/lite/api/rest-api>

| Метод | Что даёт |
|---|---|
| `GET https://api.holyworld.me/v1/health` | статус сервиса |
| `GET https://api.holyworld.me/v1/servers` | `{server_id: имя}` |
| `GET https://api.holyworld.me/v1/events` | активные ивенты: `{server_id: [{id, instanceId, metadata:{displayName, rare}}]}` |
| `GET https://api.holyworld.me/v1/events?server=LITE_NEW_ANARCHY_1` | то же по одному серверу |

Тип груза определяется полем `metadata.rare`:

- `PEACEFUL` — **Мирный груз**
- `DEADLY` — Смертельный груз
- `NORMAL` — Обычный груз

## Какие серверы парсим

По умолчанию **только 1.16** (`LITE_ANARCHY_*`), вся линейка 1.21
(`LITE_NEW_ANARCHY_*`) игнорируется. Список исключений задаётся переменной
окружения `EXCLUDE_PREFIXES` (префиксы через запятую), по умолчанию
`LITE_NEW_ANARCHY_`.

## Команды бота

- `/cargo` — активные мирные грузы; `/cargo лайт` — фильтр по названию/ID сервера
- `/all` — все активные ивенты
- `/sub` — подписаться на мирный груз по всем серверам
- `/sub <фильтр>` — подписка на конкретный сервер
- `/unsub`, `/subs` — отписка и список подписок
- `/status` — связь с API

Фоновая задача опрашивает API каждые 30 секунд (`POLL_SECONDS`) и присылает
уведомление, когда появляется новый мирный груз.

## Запуск

```powershell
cd C:\Users\ginia\OneDrive\Документы\deepseek-harness\default-workspace\tg-bot

$env:BOT_TOKEN = "123456:ABC-твой-токен-от-BotFather"
# Телеграм в РФ заблокирован — либо включай VPN, либо дай боту прокси:
# $env:TG_PROXY = "http://127.0.0.1:2334"

.\.venv\Scripts\python.exe bot.py
```

Или просто открой `run.bat` (предварительно вписав токен в него).

Проверить, что Телеграм доступен напрямую:

```powershell
Test-NetConnection api.telegram.org -Port 443
```

`TcpTestSucceeded: False` → нужен VPN или `TG_PROXY`.

## Файлы

- `holyworld.py` — клиент API и фильтры событий
- `bot.py` — сам бот (aiogram 3), подписки в `subs.db`
- `run.bat` — запуск в один клик
