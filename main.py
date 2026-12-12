"""Точка входа для Bothost (поле «Главный файл» = main.py)."""

import asyncio

from bot import main

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("остановлен")
