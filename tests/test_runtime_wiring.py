import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import config
import db
import matchmaking
import web_server
from handlers.vip_payments import process_successful_payment
from handlers.admin_mod import staff_back_or_cancel
from handlers.user import (
    RegFSM,
    EditProfileFSM,
    edit_profile_geo_label,
    edit_profile_name,
    edit_profile_gender,
    edit_profile_target_gender,
    feed_superlike_send,
    send_reg_step,
)
from main import _send_nudge, nudge_loop, start_web_app


class FakePool:
    def __init__(self):
        self.query = None
        self.params = None
        self.rows = []
        self.execute_query = None
        self.execute_params = None

    async def fetchrow(self, query, *params):
        self.query = query
        self.params = params
        return {"user_id": 2}

    async def fetch(self, query, *params):
        self.query = query
        self.params = params
        return self.rows

    async def execute(self, query, *params):
        self.execute_query = query
        self.execute_params = params


class RuntimeWiringTests(unittest.IsolatedAsyncioTestCase):
    def test_ban_guard_handles_missing_and_unbanned_users(self):
        self.assertFalse(db.is_user_banned(None))
        self.assertFalse(db.is_user_banned({"is_banned": False}))
        self.assertTrue(db.is_user_banned({"is_banned": True}))

    def test_admin_gets_vip_access_but_moderator_does_not(self):
        previous_admin_id = config.ADMIN_ID
        config.ADMIN_ID = 42
        try:
            admin = {"user_id": 42, "is_lifetime_vip": False, "vip_until": None}
            moderator = {"user_id": 43, "is_lifetime_vip": False, "vip_until": None, "role": "moderator"}
            self.assertTrue(db.is_vip_record(admin))
            self.assertFalse(db.is_vip_record(moderator))
        finally:
            config.ADMIN_ID = previous_admin_id

    def test_vip_status_accepts_naive_expiry_datetime(self):
        from datetime import datetime, timedelta, timezone
        vip = {
            "user_id": 43,
            "is_lifetime_vip": False,
            "vip_until": (datetime.now(timezone.utc) + timedelta(days=1)).replace(tzinfo=None),
        }
        self.assertTrue(db.is_vip_record(vip))

    def test_ban_duration_does_not_treat_digits_containing_zero_as_permanent(self):
        from datetime import timedelta

        self.assertEqual(db.parse_ban_duration("10 дней"), timedelta(days=10))
        self.assertEqual(db.parse_ban_duration("30 дней"), timedelta(days=30))
        self.assertIsNone(db.parse_ban_duration("навсегда"))
        with self.assertRaises(ValueError):
            db.parse_ban_duration("")

    def test_telegram_init_data_rejects_expired_auth_date(self):
        import hashlib
        import hmac
        import json
        import time
        from urllib.parse import urlencode

        old_token = config.BOT_TOKEN
        config.BOT_TOKEN = "test-token"
        try:
            fields = {
                "auth_date": str(int(time.time()) - 86401),
                "user": json.dumps({"id": 42}),
            }
            data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
            secret_key = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
            fields["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
            self.assertIsNone(web_server.verify_telegram_init_data(urlencode(fields)))
        finally:
            config.BOT_TOKEN = old_token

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

    async def test_successful_nudge_delivery_records_send_time(self):
        bot = SimpleNamespace(send_message=AsyncMock())

        with patch("main.db.update_user", new_callable=AsyncMock) as update_user:
            await _send_nudge(bot, 42, "ru")

        bot.send_message.assert_awaited_once()
        update_user.assert_awaited_once()
        self.assertEqual(update_user.await_args.args, (42,))
        self.assertIn("last_nudge_at", update_user.await_args.kwargs)

    async def test_nudge_loop_sends_only_after_configured_inactivity_period(self):
        fake_pool = FakePool()
        fake_pool.rows = [{"user_id": 42, "lang": "ru"}]
        bot = SimpleNamespace(send_message=AsyncMock())
        sleep_calls = 0

        async def stop_after_one_batch(_delay):
            nonlocal sleep_calls
            sleep_calls += 1
            if sleep_calls == 3:
                raise asyncio.CancelledError

        with (
            patch("main.db.pool", fake_pool),
            patch("main.asyncio.sleep", side_effect=stop_after_one_batch),
            patch("main.db.update_user", new_callable=AsyncMock) as update_user,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await nudge_loop(bot)

        self.assertIn("last_active_at < NOW()", fake_pool.query)
        self.assertIn("last_nudge_at IS NULL", fake_pool.query)
        self.assertEqual(fake_pool.params, (config.NUDGE_HOURS,))
        bot.send_message.assert_awaited_once()
        update_user.assert_awaited_once()

    async def test_menu_from_profile_returns_to_main_menu(self):
        state = AsyncMock()
        state.get_state.return_value = "EditProfileFSM:menu"
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            text="🏠 Меню",
            answer=AsyncMock(),
        )
        user = {"user_id": 42, "lang": "ru", "role": "user"}

        with (
            patch("handlers.admin_mod.db.get_user", new_callable=AsyncMock, return_value=user),
            patch("handlers.admin_mod.kb.main_menu_kb", return_value="main-menu"),
            patch("handlers.user.open_my_profile", new_callable=AsyncMock) as open_profile,
        ):
            await staff_back_or_cancel(message, state)

        state.clear.assert_awaited_once()
        message.answer.assert_awaited_once()
        open_profile.assert_not_awaited()

    async def test_profile_name_can_be_changed(self):
        user = {"user_id": 42, "lang": "ru"}
        state = AsyncMock()
        message = SimpleNamespace(from_user=SimpleNamespace(id=42), text="New Name")

        with (
            patch("handlers.user.db.get_user", new_callable=AsyncMock, return_value=user),
            patch("handlers.user.db.update_user", new_callable=AsyncMock) as update_user,
            patch("handlers.user.open_my_profile", new_callable=AsyncMock),
        ):
            await edit_profile_name(message, state)

        update_user.assert_awaited_once_with(42, name="New Name")

    async def test_geo_label_is_saved_without_discarding_coordinates(self):
        user = {"user_id": 42, "lang": "ru"}
        state = AsyncMock()
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            text="Узбекистан, Янгиюль",
        )

        with (
            patch("handlers.user.db.get_user", new_callable=AsyncMock, return_value=user),
            patch("handlers.user.db.update_user", new_callable=AsyncMock) as update_user,
            patch("handlers.user.open_my_profile", new_callable=AsyncMock),
        ):
            await edit_profile_geo_label(message, state)

        update_user.assert_awaited_once_with(
            42,
            country_code="UZ",
            country="Узбекистан",
            city="Янгиюль",
            has_geo=True,
        )

    async def test_profile_gender_change_requests_verification_video(self):
        user = {"user_id": 42, "lang": "ru"}
        state = AsyncMock()
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            text="👩 Девушка",
            answer=AsyncMock(),
        )

        with (
            patch("handlers.user.db.get_user", new_callable=AsyncMock, return_value=user),
            patch("handlers.user.db.cancel_user_verifications", new_callable=AsyncMock) as cancel_ver,
            patch("handlers.user.db.update_user", new_callable=AsyncMock) as update_user,
        ):
            await edit_profile_gender(message, state)

        cancel_ver.assert_awaited_once_with(42, reset_verified=True)
        update_user.assert_awaited_once_with(
            42,
            gender="F",
            is_verified=False,
            verify_pending=False,
            verify_status="none",
            verify_video_id=None,
        )
        state.set_state.assert_awaited_once_with(EditProfileFSM.verify_video)
        message.answer.assert_awaited_once()

    async def test_profile_target_gender_change_is_saved(self):
        user = {"user_id": 42, "lang": "ru"}
        state = AsyncMock()
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            text="👩 Девушек",
        )

        with (
            patch("handlers.user.db.get_user", new_callable=AsyncMock, return_value=user),
            patch("handlers.user.db.update_user", new_callable=AsyncMock) as update_user,
            patch("handlers.user.open_my_profile", new_callable=AsyncMock),
        ):
            await edit_profile_target_gender(message, state)

        update_user.assert_awaited_once_with(42, target_gender="F")

    async def test_legacy_vip_payment_payload_grants_vip_and_notifies_user(self):
        message = SimpleNamespace(
            successful_payment=SimpleNamespace(
                invoice_payload="vip:month:30",
                telegram_payment_charge_id="charge-id",
                total_amount=120,
            ),
            from_user=SimpleNamespace(id=42),
            answer=AsyncMock(),
        )
        paid_user = {"user_id": 42, "lang": "ru"}

        with patch(
            "handlers.vip_payments.db.apply_vip_payment",
            new_callable=AsyncMock,
            return_value=paid_user,
        ) as apply_vip_payment:
            await process_successful_payment(message)

        apply_vip_payment.assert_awaited_once_with(
            user_id=42,
            charge_id="charge-id",
            tariff="month",
            amount=120,
            days=config.VIP_TARIFFS["month"]["days"],
            lifetime=False,
        )
        message.answer.assert_awaited_once()

    async def test_refund_request_is_scoped_and_requires_paid_unexpired_payment(self):
        fake_pool = FakePool()
        previous_pool = db.pool
        db.pool = fake_pool
        try:
            result = await db.request_payment_refund(user_id=42, payment_id=17)
        finally:
            db.pool = previous_pool

        self.assertEqual(result, {"user_id": 2})
        self.assertIn("user_id = $2", fake_pool.query)
        self.assertIn("status = 'paid'", fake_pool.query)
        self.assertIn("refund_deadline > NOW()", fake_pool.query)
        self.assertEqual(fake_pool.params, (17, 42))

    async def test_vip_superlike_accepts_regular_audio_file(self):
        from datetime import datetime, timedelta, timezone

        viewer = {
            "user_id": 42,
            "lang": "ru",
            "is_lifetime_vip": False,
            "vip_until": datetime.now(timezone.utc) + timedelta(days=1),
        }
        target = {"user_id": 84, "lang": "ru"}
        fake_pool = FakePool()
        state = AsyncMock()
        state.get_data.return_value = {"current_target_id": 84}
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            text=None,
            audio=SimpleNamespace(file_id="audio-file-id"),
            voice=None,
            video_note=None,
            answer=AsyncMock(),
        )

        with (
            patch("handlers.user.db.get_user", new_callable=AsyncMock, side_effect=[viewer, target]),
            patch("handlers.user.db.pool", fake_pool),
            patch("handlers.user.db.mark_like_seen", new_callable=AsyncMock),
            patch("handlers.user.handle_mutual_or_notify", new_callable=AsyncMock),
            patch("handlers.user.show_next_feed_card", new_callable=AsyncMock),
        ):
            await feed_superlike_send(message, state)

        self.assertIn("audio_file_id", fake_pool.execute_query)
        self.assertEqual(fake_pool.execute_params[-1], "audio-file-id")
        message.answer.assert_awaited_once()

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
        self.assertIn("incoming.viewed_at > NOW() - INTERVAL '3 hours'", fake_pool.query)
        self.assertLess(
            fake_pool.query.index("CASE WHEN EXISTS"),
            fake_pool.query.index("CASE WHEN LOWER(COALESCE(u.city"),
        )
        self.assertNotIn("is_paused", fake_pool.query)
        self.assertNotIn("photo_file_id", fake_pool.query)

    async def test_incoming_likes_are_hidden_until_three_hours_pass(self):
        previous_pool = db.pool
        fake_pool = FakePool()
        db.pool = fake_pool
        try:
            rows = await db.get_incoming_likes(42)
        finally:
            db.pool = previous_pool

        self.assertEqual(rows, [])
        self.assertEqual(fake_pool.params, (42,))
        self.assertIn("lv.action = 'superlike'", fake_pool.query)
        self.assertIn("OR lv.viewed_at <= NOW() - INTERVAL '3 hours'", fake_pool.query)
        self.assertIn("lv.is_seen_by_target = FALSE", fake_pool.query)
        self.assertIn("lv.audio_file_id", fake_pool.query)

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
