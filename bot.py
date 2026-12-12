r"""Телеграм-бот: активные ивенты HolyWorld, в первую очередь «Мирный груз».

Запуск (PowerShell):
    $env:BOT_TOKEN="123456:ABC..."
    .\.venv\Scripts\python.exe bot.py

Если Телеграм недоступен напрямую (РКН), задай прокси:
    $env:TG_PROXY="http://127.0.0.1:2334"

Документация API: https://wiki.holyworld.me/lite/api/rest-api
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

import holyworld as hw

BASE_DIR = Path(__file__).resolve().parent
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "30"))
MSK = ZoneInfo("Europe/Moscow")


def resolve_data_dir() -> Path:
    """Каталог для subs.db: DATA_DIR -> /app/data (Bothost) -> папка скрипта."""
    env = os.getenv("DATA_DIR", "").strip()
    for candidate in (Path(env) if env else None, Path("/app/data")):
        if candidate and candidate.is_dir():
            return candidate
    return BASE_DIR


def resolve_token() -> str:
    """BOT_TOKEN из окружения, иначе из файла token.txt рядом со скриптом."""
    token = os.getenv("BOT_TOKEN", "").strip()
    if token:
        return token
    for name in ("token.txt", ".token"):
        p = BASE_DIR / name
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
    return ""


DB_PATH = resolve_data_dir() / "subs.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("hwbot")


# ---------------------------------------------------------------- хранилище

class Storage:
    """Подписки: (user_id, server); server='*' — все серверы."""

    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._conn:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS subs (
                       user_id  INTEGER NOT NULL,
                       server   TEXT    NOT NULL DEFAULT '*',
                       added_at TEXT    NOT NULL,
                       PRIMARY KEY (user_id, server)
                   )"""
            )

    def add(self, user_id: int, server: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO subs(user_id, server, added_at) VALUES (?,?,?)",
                (user_id, server, datetime.now(MSK).isoformat(timespec="seconds")),
            )
            return cur.rowcount > 0

    def remove(self, user_id: int, server: str | None = None) -> int:
        with self._lock, self._conn:
            if server is None:
                cur = self._conn.execute("DELETE FROM subs WHERE user_id=?", (user_id,))
            else:
                cur = self._conn.execute(
                    "DELETE FROM subs WHERE user_id=? AND server=?", (user_id, server)
                )
            return cur.rowcount

    def of_user(self, user_id: int) -> list[str]:
        with self._lock:
            return [
                r[0]
                for r in self._conn.execute(
                    "SELECT server FROM subs WHERE user_id=? ORDER BY server", (user_id,)
                )
            ]

    def all_subs(self) -> list[tuple[int, str]]:
        with self._lock:
            return list(self._conn.execute("SELECT user_id, server FROM subs"))

    def matches(self, server_id: str) -> list[int]:
        """Кому слать уведомление про этот сервер."""
        needle = server_id.lower()
        name = hw.server_names_cache.get(server_id, "").lower()
        out: list[int] = []
        for user_id, sub in self.all_subs():
            s = sub.lower()
            if s == "*" or s in needle or (name and s in name):
                out.append(user_id)
        return out


store: Storage  # создаётся в main()


# ---------------------------------------------------------------- форматирование

def fmt_cargo(items: list[dict]) -> str:
    if not items:
        return "Сейчас нет активных <b>Мирных грузов</b>. 😴\n\n<i>/all — все ивенты</i>"
    lines = [f"🕊 <b>Мирный груз</b> — активен на {len(items)} серв.:", ""]
    for it in items:
        lines.append(f"• <b>{it['server_name']}</b>  <code>{it['server_id']}</code>")
    lines += ["", "<i>/all — показать вообще все ивенты</i>"]
    return "\n".join(lines)


def fmt_all(items: list[dict]) -> str:
    if not items:
        return "Активных ивентов сейчас нет. 😴"
    grouped: dict[str, list[dict]] = {}
    for it in items:
        grouped.setdefault(it["server_id"], []).append(it)
    lines = ["<b>Активные ивенты HolyWorld</b>", ""]
    for sid in sorted(grouped):
        core = grouped[sid][0]
        lines.append(f"<b>{core['server_name']}</b>  <code>{sid}</code>")
        for it in grouped[sid]:
            lines.append(f"   • {it['kind']}")
        lines.append("")
    return "\n".join(lines).rstrip()


HELP = (
    "<b>Что умею</b>\n\n"
    "/cargo — активные «Мирные грузы»\n"
    "/cargo <i>часть названия</i> — только по нужному серверу\n"
    "/all — все активные ивенты\n"
    "/sub — подписаться на мирный груз (все серверы)\n"
    "/sub <i>часть названия</i> — подписка на конкретный сервер\n"
    "/unsub — отписаться\n"
    "/subs — мои подписки\n"
    "/status — проверка связи с API\n\n"
    f"API проверяю каждые {POLL_SECONDS} сек, о новом мирном грузе пишу сам."
)


# ---------------------------------------------------------------- хендлеры

def make_router() -> "Dispatcher":
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        await message.answer(
            "Йо. Я слежу за ивентами HolyWorld и ищу <b>Мирный груз</b>.\n\n" + HELP
        )

    @dp.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        await message.answer(HELP)

    @dp.message(Command("cargo"))
    async def cmd_cargo(message: Message) -> None:
        arg = (message.text or "").partition(" ")[2].strip() or None
        try:
            items = await asyncio.to_thread(hw.peaceful_cargo, arg)
        except hw.ApiError as e:
            await message.answer(f"⚠️ API HolyWorld не ответил: {e}")
            return
        await message.answer(fmt_cargo(items))

    @dp.message(Command("all"))
    async def cmd_all(message: Message) -> None:
        arg = (message.text or "").partition(" ")[2].strip() or None
        try:
            await asyncio.to_thread(hw.refresh_servers)
            events = await asyncio.to_thread(hw.get_events)
            items = await asyncio.to_thread(hw.find_events, events, server_filter=arg)
        except hw.ApiError as e:
            await message.answer(f"⚠️ API HolyWorld не ответил: {e}")
            return
        await message.answer(fmt_all(items))

    @dp.message(Command("sub"))
    async def cmd_sub(message: Message) -> None:
        arg = (message.text or "").partition(" ")[2].strip() or "*"
        added = await asyncio.to_thread(store.add, message.from_user.id, arg)
        if added:
            where = "все серверы" if arg == "*" else arg
            await message.answer(f"✅ Подписался на мирный груз: <b>{where}</b>")
        else:
            await message.answer("Ты уже подписан на это.")

    @dp.message(Command("unsub"))
    async def cmd_unsub(message: Message) -> None:
        arg = (message.text or "").partition(" ")[2].strip() or None
        removed = await asyncio.to_thread(store.remove, message.from_user.id, arg)
        await message.answer("Готово, отписал." if removed else "Нечего отписывать.")

    @dp.message(Command("subs"))
    async def cmd_subs(message: Message) -> None:
        subs = await asyncio.to_thread(store.of_user, message.from_user.id)
        if not subs:
            await message.answer("Подписок нет. /sub — подписаться на все серверы.")
            return
        names = ["все серверы" if s == "*" else s for s in subs]
        await message.answer("Твои подписки:\n" + "\n".join(f"• {n}" for n in names))

    @dp.message(Command("status"))
    async def cmd_status(message: Message) -> None:
        try:
            health = await asyncio.to_thread(hw._get, "/v1/health")
            servers = await asyncio.to_thread(hw.refresh_servers)
            await message.answer(
                f"✅ API HolyWorld: {health.get('status', '?')}\n"
                f"Серверов в списке: {len(servers)}"
            )
        except hw.ApiError as e:
            await message.answer(f"⚠️ {e}")

    return dp


# ---------------------------------------------------------------- фоновый опрос

def notify_text(item: dict) -> str:
    return (
        "🚨 <b>Мирный груз!</b>\n\n"
        f"Сервер: <b>{item['server_name']}</b>  <code>{item['server_id']}</code>\n"
        f"Время: {datetime.now(MSK):%H:%M} МСК\n\n"
        "<i>/cargo — все активные</i>"
    )


async def check_once(bot: Bot, seen: set[tuple[str, str]], *, first: bool) -> set[tuple[str, str]]:
    """Один проход: опросить API, разослать уведомления о новых грузах.

    Возвращает актуальное множество (server_id, instance_id).
    При first=True ничего не рассылает — только запоминает текущее состояние.
    """
    items = await asyncio.to_thread(hw.peaceful_cargo)
    current = {(it["server_id"], str(it["instance_id"])) for it in items}

    if first:
        log.info("стартовое состояние: %d мирных грузов", len(current))
        return current

    for it in items:
        if (it["server_id"], str(it["instance_id"])) in seen:
            continue
        text = notify_text(it)
        log.info("новый мирный груз: %s (%s)", it["server_name"], it["server_id"])
        for user_id in await asyncio.to_thread(store.matches, it["server_id"]):
            try:
                await bot.send_message(user_id, text)
            except TelegramForbiddenError:
                await asyncio.to_thread(store.remove, user_id, None)
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
                try:
                    await bot.send_message(user_id, text)
                except Exception:  # noqa: BLE001
                    pass
            except Exception as e:  # noqa: BLE001
                log.warning("не смог отправить %s: %s", user_id, e)
            await asyncio.sleep(0.05)
    return current


async def poll_loop(bot: Bot) -> None:
    """Раз в POLL_SECONDS смотрит активные мирные грузы и шлёт уведомления о новых."""
    seen: set[tuple[str, str]] = set()
    first = True
    while True:
        try:
            seen = await check_once(bot, seen, first=first)
            first = False
        except hw.ApiError as e:
            log.warning("опрос API: %s", e)
        except Exception as e:  # noqa: BLE001
            log.exception("ошибка в poll_loop: %s", e)
        await asyncio.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- запуск

async def main() -> None:
    global store

    token = resolve_token()
    if not token:
        print(
            "Нет токена бота. Задай переменную окружения BOT_TOKEN "
            "или положи токен в файл token.txt рядом с bot.py."
        )
        raise SystemExit(1)

    store = Storage(DB_PATH)
    log.info("база подписок: %s", DB_PATH)

    proxy = os.getenv("TG_PROXY", "").strip() or None
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(
        token=token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = make_router()

    me = await bot.get_me()
    log.info("запущен как @%s (id %s)", me.username, me.id)

    poller = asyncio.create_task(poll_loop(bot))
    try:
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        poller.cancel()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("остановлен")
