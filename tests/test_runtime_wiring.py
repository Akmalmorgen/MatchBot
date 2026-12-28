import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import config
import db
import matchmaking
from handlers.user import RegFSM, send_reg_step
from main import _send_nudge, start_web_app


class FakePool:
    def __init__(self):
        self.query = None
        self.params = None

    async def fetchrow(self, query, *params):
        self.query = query
        self.params = params
        return {"user_id": 2}


class RuntimeWiringTests(unittest.IsolatedAsyncioTestCase):
    def test_ban_guard_handles_missing_and_unbanned_users(self):
        self.assertFalse(db.is_user_banned(None))
        self.assertFalse(db.is_user_banned({"is_banned": False}))
        self.assertTrue(db.is_user_banned({"is_banned": True}))

    async def test_unknown_registration_step_restarts_onboarding(self):
        state = AsyncMock()
        message = SimpleNamespace(answer=AsyncMock())
        user = {"user_id": 42, "lang": "ru", "reg_step": "lang_rules"}

        with patch("handlers.user.db.update_user", new_callable=AsyncMock) as update_user:
            await send_reg_step(message, state, user)

        update_user.assert_awaited_once_with(42, reg_step="lang")
        state.set_state.assert_awaited_once_with(RegFSM.lang)
        message.answer.assert_awaited_once()

    async def test_failed_nudge_delivery_remains_eligible_for_retry(self):
        bot = SimpleNamespace(send_message=AsyncMock(side_effect=RuntimeError("delivery failed")))

        with patch("main.db.update_user", new_callable=AsyncMock) as update_user:
            await _send_nudge(bot, 42, "ru")

        bot.send_message.assert_awaited_once()
        update_user.assert_not_awaited()

    async def test_successful_nudge_delivery_marks_reminder_sent(self):
        bot = SimpleNamespace(send_message=AsyncMock())

        with patch("main.db.update_user", new_callable=AsyncMock) as update_user:
            await _send_nudge(bot, 42, "ru")

        bot.send_message.assert_awaited_once()
        update_user.assert_awaited_once_with(42, reminder_sent=True)

    async def test_matchmaking_queries_current_user_columns(self):
        previous_pool = db.pool
        fake_pool = FakePool()
        db.pool = fake_pool
        viewer = {
            "user_id": 1,
            "age": 24,
            "gender": "M",
            "target_gender": "F",
            "lang": "ru",
            "is_lifetime_vip": False,
            "vip_until": None,
            "vip_filter_country": None,
            "country_code": "RU",
            "city": "Moscow",
            "geo_lat": 55.75,
            "geo_lon": 37.61,
        }
        try:
            result = await matchmaking.find_next_candidate(viewer)
        finally:
            db.pool = previous_pool

        self.assertEqual(result["user_id"], 2)
        self.assertIn("u.photo_id IS NOT NULL", fake_pool.query)
        self.assertIn("u.is_banned = FALSE", fake_pool.query)
        self.assertIn("u.geo_lat", fake_pool.query)
        self.assertNotIn("is_paused", fake_pool.query)
        self.assertNotIn("photo_file_id", fake_pool.query)

    async def test_web_app_factory_is_used_and_health_route_exists(self):
        previous_host, previous_port = config.HOST, config.PORT
        config.HOST, config.PORT = "127.0.0.1", 0
        runner = None
        try:
            runner = await start_web_app(None)
            routes = {route.resource.canonical for route in runner.app.router.routes()}
            self.assertIn("/health", routes)
            self.assertIn("/api/likes", routes)
            self.assertIn("/api/action", routes)
        finally:
            if runner:
                await runner.cleanup()
            config.HOST, config.PORT = previous_host, previous_port


if __name__ == "__main__":
    unittest.main()
