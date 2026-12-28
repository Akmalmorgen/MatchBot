import asyncio
import logging

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import config
import db
from locales import t
from middlewares import UserSyncAndGuardMiddleware
from handlers import user, vip_payments, admin_mod
from web_server import create_web_app

logging.basicConfig(level=logging.INFO)


async def retention_nudge_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(3600 * 6)
            users = await db.get_inactive_users_for_nudge()
            for u in users:
                try:
                    await bot.send_message(u["user_id"], t(u.get("lang") or "ru", "nudge_msg"))
                except Exception:
                    pass
                await db.mark_reminder_sent(u["user_id"])
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.warning(f"Retention loop error: {e}")


async def main() -> None:
    await db.init_db()

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    mw = UserSyncAndGuardMiddleware()
    dp.message.middleware(mw)
    dp.callback_query.middleware(mw)

    dp.include_router(admin_mod.router)
    dp.include_router(vip_payments.router)
    dp.include_router(user.router)

    web_app = create_web_app(bot)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()
    logging.info(f"HTTP server listening on 0.0.0.0:{config.PORT}")

    nudge_task = asyncio.create_task(retention_nudge_loop(bot))

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        nudge_task.cancel()
        await runner.cleanup()
        await db.close_db()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())