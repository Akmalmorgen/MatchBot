import asyncio
import inspect
import logging
import os
from datetime import datetime, timezone
from typing import Optional
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonCommands

import config
import db
import web_server
from middlewares import UserSyncAndGuardMiddleware
from locales import t
from handlers import user, vip_payments, admin_mod

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


async def setup_bot_menu(bot: Bot) -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="🔄 Перезапустить / Главное меню"),
    ])
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())


async def start_web_app(bot: Bot) -> Optional[web.AppRunner]:
    app: Optional[web.Application] = None

    for attr_name in ("create_web_app", "create_app", "build_app", "make_app", "init_app", "get_app"):
        factory = getattr(web_server, attr_name, None)
        if callable(factory):
            sig = inspect.signature(factory)
            res = factory(bot) if len(sig.parameters) >= 1 else factory()
            app = await res if inspect.isawaitable(res) else res
            break

    if app is None and isinstance(getattr(web_server, "app", None), web.Application):
        app = web_server.app

    if app is None:
        app = web.Application()

        async def health(_request: web.Request) -> web.Response:
            return web.Response(text="OK")

        async def webapp_page(_request: web.Request) -> web.StreamResponse:
            index_path = os.path.join(os.path.dirname(__file__), "webapp", "index.html")
            if os.path.exists(index_path):
                return web.FileResponse(index_path)
            return web.Response(text="WebApp not found", status=404)

        app.router.add_get("/", health)
        app.router.add_get("/health", health)
        app.router.add_get("/webapp", webapp_page)

    app["bot"] = bot
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, config.HOST, config.PORT)
    await site.start()
    logging.info("Web server started on %s:%s", config.HOST, config.PORT)
    return runner


async def _send_nudge(bot: Bot, user_id: int, lang: str) -> None:
    try:
        await bot.send_message(user_id, t(lang, "nudge_msg"))
    except Exception as e:
        logging.warning("Failed to send reminder to user %s: %s", user_id, e)
        return
    await db.update_user(user_id, last_nudge_at=datetime.now(timezone.utc))


async def nudge_loop(bot: Bot) -> None:
    while True:
        await asyncio.sleep(config.NUDGE_INTERVAL_SEC)
        try:
            if not db.pool:
                continue
            rows = await db.pool.fetch(
                """
                SELECT user_id, lang
                FROM users
                WHERE reg_step = 'completed'
                  AND is_active = TRUE
                  AND is_banned = FALSE
                  AND last_active_at < NOW() - ($1::double precision * INTERVAL '1 hour')
                  AND (
                      last_nudge_at IS NULL
                      OR last_nudge_at < NOW() - ($1::double precision * INTERVAL '1 hour')
                  )
                ORDER BY last_nudge_at NULLS FIRST, last_active_at
                LIMIT 100
                """,
                config.NUDGE_HOURS,
            )
            for r in rows:
                await _send_nudge(bot, r["user_id"], r["lang"])
                await asyncio.sleep(0.05)
        except Exception as e:
            logging.warning("Nudge loop error: %s", e)


async def main() -> None:
    await db.init_db()

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    guard = UserSyncAndGuardMiddleware()
    dp.message.middleware(guard)
    dp.callback_query.middleware(guard)

    # Порядок важен: user.router последний, так как в нём общий обработчик онбординга
    dp.include_routers(
        admin_mod.router,
        vip_payments.router,
        user.router,
    )

    await setup_bot_menu(bot)
    web_runner = await start_web_app(bot)
    nudge_task = asyncio.create_task(nudge_loop(bot))

    try:
        await bot.delete_webhook(drop_pending_updates=False)
        logging.info("Bot polling started")
        await dp.start_polling(bot)
    finally:
        nudge_task.cancel()
        if web_runner:
            await web_runner.cleanup()
        await db.close_db()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
