"""Entrypoint running the aiogram bot and aiohttp bridge API concurrently."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from aiohttp import web

from .api import create_bridge_app
from .config import Settings
from .db import Database
from .handlers import admin, payments, user
from .server_adapter import build_server_adapter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger(__name__)


async def _set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Главное меню"),
            BotCommand(command="number", description="Получить / показать номер +69"),
            BotCommand(command="stars", description="Купить KuniGram Stars"),
            BotCommand(command="premium", description="Купить KuniGram Premium"),
            BotCommand(command="profile", description="Мой профиль"),
            BotCommand(command="admin", description="Админ-панель"),
        ]
    )


async def run() -> None:
    settings = Settings.from_env()
    db = Database(settings.db_path)
    await db.connect()

    adapter = build_server_adapter(settings)
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher()
    dp["settings"] = settings
    dp["db"] = db
    dp["adapter"] = adapter
    dp.include_router(admin.router)
    dp.include_router(payments.router)
    dp.include_router(user.router)

    async def send_otp_message(tg_id: int, text: str) -> None:
        await bot.send_message(tg_id, text)

    bridge_app = create_bridge_app(db, settings, send_otp_message)
    runner = web.AppRunner(bridge_app)
    await runner.setup()
    site = web.TCPSite(runner, settings.bridge_host, settings.bridge_port)
    await site.start()
    log.info("Bridge REST API listening on http://%s:%s", settings.bridge_host, settings.bridge_port)
    if not settings.bridge_api_secret:
        log.warning("BRIDGE_API_SECRET is not set — protected /api/v1/* endpoints will return 503.")

    try:
        await _set_bot_commands(bot)
        log.info("Starting KuniGram Bot polling...")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        log.info("Shutting down KuniGram Bot...")
        await runner.cleanup()
        await adapter.close()
        await db.close()
        await bot.session.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
