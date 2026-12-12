# Деплой бота (не на домашнем ПК)

С домашнего ПК бот работать не будет без VPN: `api.telegram.org` в РФ блокируется.
На зарубежном хосте открыты оба API — и Телеграм, и `api.holyworld.me`.

---

## Bothost (bothost.ru)

Готовый архив: `tg-bot-bothost.zip` (в корне рабочей папки, 7 КБ).
Внутри: `main.py`, `bot.py`, `holyworld.py`, `requirements.txt`, `bothost.json`, `token.txt`.

### Шаги

1. Регистрация на <https://bothost.ru/register.php>.
2. Деплой — два пути:
   - **Архив** (только тариф Базовый/Pro, 99 ₽): профиль → «Интерфейс» → включить
     «Загрузка бота из архива» → дашборд → «Загрузить из архива» → залить zip →
     название + токен + главный файл `main.py` → «Задеплоить».
   - **Git** (работает и на бесплатном Starter): залить папку в GitHub и подключить
     репозиторий при создании бота.
3. Переменные окружения (панель бота → Settings → Env): `BOT_TOKEN` = токен.
   Если на тарифе переменные недоступны — токен уже лежит в `token.txt` внутри архива.
4. Логи: на карточке бота. Ожидаемо:
   ```
   INFO hwbot: база подписок: /app/data/subs.db
   INFO hwbot: запущен как @имя_бота (id 123456)
   INFO hwbot: стартовое состояние: N мирных грузов
   ```

### Что важно знать про Bothost

- **База.** На free-тарифе данные стираются при рестарте; на платных сохраняется
  в `/app/data`. Код уже сам выбирает `/app/data`, если он существует.
- **Блокировка Telegram.** Ноды Bothost в РФ. Если бот в логах падает с
  `Connection timeout` / `Cannot connect to host api.telegram.org` — значит с их
  стороны Телеграм тоже закрыт. Тогда нужен прокси: переменная `TG_PROXY`
  (`http://user:pass@host:port`), код её поддерживает.
- **Python 3.11** указывается в `bothost.json`, зависимость `aiogram>=3.20` ставится
  из `requirements.txt` автоматически.

---

## Альтернативы

---

## Вариант A. Railway (самый быстрый)

```powershell
npm i -g @railway/cli
railway login                      # откроется браузер, войди через GitHub
cd tg-bot
railway init                       # создать проект
railway variables --set "BOT_TOKEN=909...:AAH..."
railway up                         # соберёт Dockerfile и запустит
railway logs                       # смотреть логи
```

Плюсы: 5 минут, ничего не настраивать. Минусы: бесплатный триал (~$5), потом ~$5/мес.

## Вариант B. Fly.io

```powershell
flyctl auth signup
cd tg-bot
flyctl launch --no-deploy --name hw-events-bot --region ams
flyctl secrets set BOT_TOKEN="909...:AAH..."
flyctl deploy
flyctl logs
```

Плюсы: дешёво, близко к РФ (Амстердам). Нужна карта для верификации.

## Вариант C. Обычный VPS (100–200 ₽/мес)

На сервере (Ubuntu):

```bash
sudo apt update && sudo apt install -y docker.io
docker build -t hwbot .
docker run -d --restart=always --name hwbot \
  -e BOT_TOKEN="909...:AAH..." \
  -v /opt/hwbot:/app/data \
  hwbot
docker logs -f hwbot
```

Плюсы: полный контроль, работает годами. Минусы: платно, надо выбрать провайдера.

## Вариант D. Oracle Cloud Always Free

Бесплатная навсегда VM (ARM Ampere, 4 ядра / 24 ГБ RAM). Регистрация требует карту
(списывают $1 и возвращают). Дальше — как в варианте C. Дольше настраивать.

---

## Важно про данные

`subs.db` (подписки) лежит рядом с `bot.py`. На Railway/Render файловая система
контейнера эфемерная — после редеплоя подписки обнулятся. Если это критично,
примонтируй volume и положи БД в него (переменная окружения `DB_PATH`, при желании
добавлю).

## Проверка после деплоя

В логах должно быть:

```
INFO hwbot: запущен как @имя_бота (id 123456)
INFO hwbot: стартовое состояние: N мирных грузов
```

Дальше пиши боту `/start`, затем `/cargo` и `/sub`.
