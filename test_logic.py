r"""Офлайн-тест логики уведомлений: без Телеграма и без сети.

Запуск: .venv\Scripts\python.exe test_logic.py
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bot  # noqa: E402
import holyworld as hw  # noqa: E402


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        self.sent.append((chat_id, text))


def make_event(server: str, name: str, instance: str) -> dict:
    return {
        "server_id": server,
        "server_name": name,
        "instance_id": instance,
        "event_id": "CARGO",
        "rare": "PEACEFUL",
        "kind": "Мирный груз",
    }


async def run() -> None:
    tmp = Path(tempfile.mkdtemp()) / "subs.db"
    bot.store = bot.Storage(tmp)

    bot.store.add(1001, "*")                     # подписан на все серверы
    bot.store.add(1002, "LITE_NEW_ANARCHY_4")    # только на ДуоЛайт #4
    bot.store.add(1003, "КланЛайт")              # по названию

    a = make_event("LITE_NEW_ANARCHY_1", "СолоЛайт 1.21 #1", "inst-a")
    b = make_event("LITE_NEW_ANARCHY_4", "ДуоЛайт 1.21 #4", "inst-b")

    state = {"items": [a]}
    hw.peaceful_cargo = lambda server_filter=None: state["items"]  # type: ignore[assignment]
    # имена серверов в проде подтягивает peaceful_cargo(); в тесте задаём вручную
    hw.server_names_cache = {
        "LITE_NEW_ANARCHY_1": "СолоЛайт 1.21 #1",
        "LITE_NEW_ANARCHY_4": "ДуоЛайт 1.21 #4",
        "LITE_NEW_ANARCHY_7": "КланЛайт 1.21 #7",
    }

    fake = FakeBot()

    # 1) первый проход — только запоминает, ничего не шлёт
    seen = await bot.check_once(fake, set(), first=True)
    assert seen == {("LITE_NEW_ANARCHY_1", "inst-a")}, seen
    assert fake.sent == [], "на старте не должно быть уведомлений"

    # 2) появился новый груз — уведомление подписчикам «все» и «сервер #4»
    state["items"] = [a, b]
    seen = await bot.check_once(fake, seen, first=False)
    assert len(fake.sent) == 2, fake.sent
    assert {uid for uid, _ in fake.sent} == {1001, 1002}, fake.sent
    assert all("ДуоЛайт" in text for _, text in fake.sent)

    # 3) тот же груз на следующем проходе — повторов нет
    fake.sent.clear()
    seen = await bot.check_once(fake, seen, first=False)
    assert fake.sent == [], f"дубли: {fake.sent}"

    # 4) груз закончился и начался заново с новым instanceId — снова уведомление
    state["items"] = [a, make_event("LITE_NEW_ANARCHY_4", "ДуоЛайт 1.21 #4", "inst-b2")]
    await bot.check_once(fake, seen, first=False)
    assert len(fake.sent) == 2, fake.sent

    # 5) подписка по части названия
    fake.sent.clear()
    state["items"] = [make_event("LITE_NEW_ANARCHY_7", "КланЛайт 1.21 #7", "inst-c")]
    await bot.check_once(fake, set(), first=False)
    assert {uid for uid, _ in fake.sent} == {1001, 1003}, fake.sent

    print("OK: все проверки логики уведомлений пройдены")


if __name__ == "__main__":
    asyncio.run(run())
