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
from aiogram.types import MenuButtonDefault

import config
import db
import web_server
from middlewares import UserSyncAndGuardMiddleware
from locales import t
from notifications import safe_send_message
from handlers import user, vip_payments, admin_mod

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def setup_bot_menu(bot: Bot) -> None:
    """Убирает слеш-команды из меню пользователя: вся навигация идёт через кнопки."""
    try:
        await bot.delete_my_commands()
        await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    except Exception as e:
        logger.warning("Failed to reset bot menu button: %s", e)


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
            return web.Response(text="OK", status=200)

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
    logger.info("Web server started on %s:%s", config.HOST, config.PORT)
    return runner


async def _send_nudge(bot: Bot, user_id: int, lang: str) -> None:
    ok, err = await safe_send_message(
        bot,
        user_id,
        t(lang, "nudge_msg"),
        context="nudge_loop",
    )
    if not ok:
        if err == "forbidden":
            # Пользователь заблокировал бота — снимаем с показа, чтобы не спамить API каждый час
            await db.update_user(
                user_id,
                is_active=False,
                last_nudge_at=datetime.now(timezone.utc),
            )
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
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("Nudge loop error: %s", e)


async def vip_expiry_loop(bot: Bot) -> None:
    """Фоновая проверка окончания VIP: сбрасывает VIP-фильтр страны и один раз уведомляет пользователя."""
    while True:
        await asyncio.sleep(config.VIP_EXPIRY_INTERVAL_SEC)
        try:
            if not db.pool:
                continue
            rows = await db.get_expired_vips_to_notify(limit=100)
            for r in rows:
                lang = r["lang"] or "ru"
                ok, err = await safe_send_message(
                    bot,
                    r["user_id"],
                    t(lang, "vip_expired_notify"),
                    context="vip_expiry_loop",
                )
                if ok or err == "forbidden":
                    await db.mark_vip_expiry_notified(r["user_id"])
                await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("VIP expiry loop error: %s", e)


async def main() -> None:
    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    guard = UserSyncAndGuardMiddleware()
    dp.message.middleware(guard)
    dp.callback_query.middleware(guard)

    # Порядок важен: user.router последний, так как в нём общий обработчик онбординга/меню
    dp.include_routers(
        admin_mod.router,
        vip_payments.router,
        user.router,
    )

    # Сначала поднимаем web-сервер для health-чека Render, чтобы медленные сетевые вызовы не срывали деплой
    web_runner = await start_web_app(bot)
    nudge_task: Optional[asyncio.Task] = None
    vip_task: Optional[asyncio.Task] = None

    try:
        await db.init_db()
        await setup_bot_menu(bot)
        nudge_task = asyncio.create_task(nudge_loop(bot))
        vip_task = asyncio.create_task(vip_expiry_loop(bot))
        await bot.delete_webhook(drop_pending_updates=False)
        logger.info("Bot polling started")
        await dp.start_polling(bot)
    finally:
        tasks = [task for task in (nudge_task, vip_task) if task is not None]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if web_runner:
            await web_runner.cleanup()
        await db.close_db()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
