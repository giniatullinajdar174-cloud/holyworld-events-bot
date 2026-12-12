"""Клиент публичного REST API HolyWorld (https://api.holyworld.me).

Документация: https://wiki.holyworld.me/lite/api/rest-api
Нужны только GET-запросы, авторизация не требуется.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

API_BASE = "https://api.holyworld.me"
TIMEOUT = 20

# Серверы, которые не парсим. По умолчанию — вся линейка 1.21 (LITE_NEW_ANARCHY_*).
# Переопределяется переменной окружения EXCLUDE_PREFIXES (через запятую).
EXCLUDE_PREFIXES: tuple[str, ...] = tuple(
    p.strip() for p in os.getenv("EXCLUDE_PREFIXES", "LITE_NEW_ANARCHY_").split(",") if p.strip()
)


def is_excluded(server_id: str) -> bool:
    return any(server_id.startswith(p) for p in EXCLUDE_PREFIXES)

# Типы "груза" (id события CARGO) в поле metadata.rare
CARGO_RARE = {
    "PEACEFUL": "Мирный груз",
    "DEADLY": "Смертельный груз",
    "NORMAL": "Обычный груз",
}


class ApiError(RuntimeError):
    pass


def _get(path: str) -> Any:
    url = API_BASE + path
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "HolyWorldEventsBot/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise ApiError(f"HTTP {e.code} на {path}") from e
    except Exception as e:  # таймауты, DNS, TLS
        raise ApiError(f"нет связи с api.holyworld.me: {e}") from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ApiError(f"некорректный JSON от {path}") from e


def get_servers() -> dict[str, str]:
    """{server_id: отображаемое имя}"""
    data = _get("/v1/servers")
    if not isinstance(data, dict):
        raise ApiError("неожиданный формат /v1/servers")
    return {str(k): str(v) for k, v in data.items()}


def get_events(server: str | None = None) -> dict[str, list[dict]]:
    """Активные события. {server_id: [event, ...]}"""
    path = "/v1/events" + (f"?server={server}" if server else "")
    data = _get(path)
    if server:
        # при указании server API возвращает массив
        return {server: list(data or [])}
    if not isinstance(data, dict):
        raise ApiError("неожиданный формат /v1/events")
    return {str(k): list(v or []) for k, v in data.items()}


def event_kind(event: dict) -> str:
    """Человеческое название подтипа: Мирный груз / Смертельный груз / ..."""
    meta = event.get("metadata") or {}
    rare = str(meta.get("rare") or "").upper()
    eid = str(event.get("id") or "").upper()
    if eid == "CARGO":
        return CARGO_RARE.get(rare, f"Груз ({rare or '?'})")
    name = meta.get("displayName")
    return str(name) if name else eid or "?"


def find_events(
    events: dict[str, list[dict]],
    *,
    event_id: str | None = None,
    rare: str | None = None,
    server_filter: str | None = None,
) -> list[dict]:
    """Плоский список подходящих событий с добавленными server_id/server_name."""
    out: list[dict] = []
    for server_id, items in events.items():
        if is_excluded(server_id):
            continue
        if server_filter:
            needle = server_filter.strip().lower()
            if needle not in server_id.lower() and needle not in server_names_cache.get(server_id, "").lower():
                continue
        for ev in items:
            if event_id and str(ev.get("id", "")).upper() != event_id.upper():
                continue
            if rare and str((ev.get("metadata") or {}).get("rare", "")).upper() != rare.upper():
                continue
            out.append(
                {
                    "server_id": server_id,
                    "server_name": server_names_cache.get(server_id, server_id),
                    "instance_id": ev.get("instanceId"),
                    "event_id": ev.get("id"),
                    "rare": (ev.get("metadata") or {}).get("rare"),
                    "kind": event_kind(ev),
                }
            )
    out.sort(key=lambda x: (x["server_id"], str(x["instance_id"])))
    return out


# кэш имён серверов, заполняется refresh_servers()
server_names_cache: dict[str, str] = {}


def refresh_servers() -> dict[str, str]:
    global server_names_cache
    server_names_cache = get_servers()
    return server_names_cache


def peaceful_cargo(server_filter: str | None = None) -> list[dict]:
    """Активные «Мирные грузы» (CARGO + PEACEFUL)."""
    if not server_names_cache:
        refresh_servers()
    return find_events(get_events(), event_id="CARGO", rare="PEACEFUL", server_filter=server_filter)
