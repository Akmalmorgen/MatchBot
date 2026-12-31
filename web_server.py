import hashlib
import html
import hmac
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Optional, Dict, Any
from urllib.parse import parse_qsl

import aiohttp
from aiohttp import web
from aiogram import Bot

import config
import db
from locales import t, translate_text, country_label
from keyboards import dm_url_inline
from notifications import safe_send_message, notify_new_report

logger = logging.getLogger(__name__)


def verify_telegram_init_data(init_data: str) -> Optional[Dict[str, Any]]:
    if not init_data or not config.BOT_TOKEN:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return None
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", config.BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc_hash, received_hash):
        return None
    try:
        auth_date = int(pairs["auth_date"])
    except (KeyError, TypeError, ValueError):
        return None
    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > 86400:
        return None
    user_json = pairs.get("user")
    if not user_json:
        return None
    try:
        user = json.loads(user_json)
    except (TypeError, ValueError):
        return None
    return user if isinstance(user, dict) and type(user.get("id")) is int else None


def _online_text(last_active: Optional[datetime], lang: str) -> str:
    if not last_active:
        return t(lang, "online_recent")
    if last_active.tzinfo is None:
        last_active = last_active.replace(tzinfo=timezone.utc)
    diff = (datetime.now(timezone.utc) - last_active).total_seconds()
    if diff <= 900:
        return t(lang, "online_now")
    if diff <= 86400:
        return t(lang, "online_today")
    return t(lang, "online_recent")


def create_web_app(bot: Bot) -> web.Application:
    app = web.Application()
    webapp_html = Path(__file__).parent / "webapp" / "index.html"

    async def on_startup(application: web.Application) -> None:
        application["http_session"] = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15)
        )

    async def on_cleanup(application: web.Application) -> None:
        session: Optional[aiohttp.ClientSession] = application.get("http_session")
        if session and not session.closed:
            await session.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    async def health(_request: web.Request) -> web.Response:
        return web.Response(text="OK", status=200)

    async def serve_webapp(_request: web.Request) -> web.Response:
        if not webapp_html.exists():
            return web.Response(text="WebApp not found", status=404)
        return web.Response(text=webapp_html.read_text(encoding="utf-8"), content_type="text/html")

    async def api_likes(request: web.Request) -> web.Response:
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        tg_user = verify_telegram_init_data(init_data)
        if not tg_user:
            return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
        user = await db.get_user(int(tg_user["id"]))
        if not user or not db.is_user_vip(user):
            return web.json_response({"ok": False, "error": "VIP required"}, status=403)
        v_lang = db.rec_get(user, "lang") or "ru"
        rows = await db.get_incoming_likes(user["user_id"])
        items = []
        for r in rows:
            t_lang = db.rec_get(r, "lang") or "ru"
            bio = await translate_text(db.rec_get(r, "bio") or "", t_lang, v_lang)
            raw_city = db.rec_get(r, "city") or ""
            city = await translate_text(raw_city, t_lang, v_lang) if raw_city else ""
            c_code = db.rec_get(r, "country_code")
            c_txt = country_label(c_code, v_lang) if c_code else ""
            loc = ", ".join(p for p in (c_txt, city) if p)
            raw_msg = db.rec_get(r, "message_text") or ""
            msg_txt = await translate_text(raw_msg, t_lang, v_lang) if raw_msg else ""
            items.append({
                "user_id": r["user_id"],
                "name": db.rec_get(r, "name") or t(v_lang, "unnamed_user"),
                "age": db.rec_get(r, "age") or "?",
                "gender": db.rec_get(r, "gender") or "M",
                "is_verified": bool(db.rec_get(r, "is_verified")),
                "is_vip": db.is_vip_record(r),
                "location": loc,
                "online_status": _online_text(db.rec_get(r, "last_active_at"), v_lang),
                "bio": bio,
                "message_text": msg_txt,
                "media_type": db.rec_get(r, "media_type"),
                "media_file_id": db.rec_get(r, "media_file_id"),
                "photo_file_id": db.rec_get(r, "photo_file_id"),
            })
        return web.json_response({"ok": True, "lang": v_lang, "items": items})

    async def api_action(request: web.Request) -> web.Response:
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        tg_user = verify_telegram_init_data(init_data)
        if not tg_user:
            return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
        me = await db.get_user(int(tg_user["id"]))
        if not me or not db.is_user_vip(me):
            return web.json_response({"ok": False, "error": "VIP required"}, status=403)
        if request.content_type != "application/json":
            return web.json_response({"ok": False, "error": "Bad request"}, status=400)
        try:
            payload = await request.json()
            other_id = int(payload.get("viewer_id", 0))
        except (AttributeError, TypeError, ValueError):
            return web.json_response({"ok": False, "error": "Bad request"}, status=400)
        action = payload.get("action")
        if other_id <= 0 or action not in ("match", "skip", "report"):
            return web.json_response({"ok": False, "error": "Bad request"}, status=400)

        incoming_like = await db.pool.fetchval(
            """
            SELECT EXISTS (
                SELECT 1 FROM likes_views
                WHERE viewer_id = $1
                  AND target_id = $2
                  AND action IN ('like', 'superlike', 'matched')
                  AND is_seen_by_target = FALSE
                  AND (
                      action = 'superlike'
                      OR viewed_at <= NOW() - INTERVAL '3 hours'
                  )
            )
            """,
            other_id, me["user_id"],
        )
        if not incoming_like:
            return web.json_response({"ok": False, "error": "Like not found"}, status=404)

        await db.mark_like_seen(other_id, me["user_id"])
        is_match = False
        if action == "match":
            is_match = await db.record_interaction(me["user_id"], other_id, "like")
            other = await db.get_user(other_id)
            if other and is_match:
                me_lang = db.rec_get(me, "lang") or "ru"
                other_lang = db.rec_get(other, "lang") or "ru"
                me_name = html.escape(db.rec_get(me, "name") or t(other_lang, "unnamed_user"))
                other_name = html.escape(db.rec_get(other, "name") or t(me_lang, "unnamed_user"))
                await safe_send_message(
                    bot,
                    me["user_id"],
                    t(me_lang, "match_msg", name=other_name, age=db.rec_get(other, "age") or "?"),
                    reply_markup=dm_url_inline(lang=me_lang, username=db.rec_get(other, "username"), user_id=other_id),
                    context="webapp_match_me",
                )
                await safe_send_message(
                    bot,
                    other_id,
                    t(other_lang, "match_msg", name=me_name, age=db.rec_get(me, "age") or "?"),
                    reply_markup=dm_url_inline(lang=other_lang, username=db.rec_get(me, "username"), user_id=me["user_id"]),
                    context="webapp_match_other",
                )
        elif action == "report":
            rep = await db.add_report(me["user_id"], other_id, "Жалоба из Mini App")
            if rep and rep["should_notify"]:
                await notify_new_report(bot, rep["id"], me["user_id"], other_id, "Жалоба из Mini App")

        return web.json_response({"ok": True, "is_match": is_match})

    async def api_media(request: web.Request) -> web.StreamResponse:
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        tg_user = verify_telegram_init_data(init_data)
        if not tg_user:
            return web.Response(status=401)
        user = await db.get_user(tg_user["id"])
        if not user or not db.is_user_vip(user):
            return web.Response(status=403)

        file_id = request.match_info["file_id"]
        is_allowed = await db.pool.fetchval(
            """
            SELECT EXISTS (
                SELECT 1
                FROM likes_views lv
                JOIN users u ON u.user_id = lv.viewer_id
                WHERE lv.target_id = $1
                  AND lv.action IN ('like', 'superlike', 'matched')
                  AND (
                      u.photo_id = $2
                      OR lv.audio_file_id = $2
                      OR lv.voice_file_id = $2
                      OR lv.video_note_file_id = $2
                  )
            )
            """,
            user["user_id"], file_id,
        )
        if not is_allowed:
            return web.Response(status=404)

        try:
            tg_file = await bot.get_file(file_id)
            file_url = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{tg_file.file_path}"
            session: Optional[aiohttp.ClientSession] = app.get("http_session")
            if session is None or session.closed:
                async with aiohttp.ClientSession() as tmp_session:
                    async with tmp_session.get(file_url) as resp:
                        if resp.status != 200:
                            return web.Response(status=404)
                        ctype = resp.headers.get("Content-Type", "application/octet-stream")
                        body = await resp.read()
                        return web.Response(body=body, content_type=ctype, headers={"Cache-Control": "private, no-store"})
            async with session.get(file_url) as resp:
                if resp.status != 200:
                    return web.Response(status=404)
                ctype = resp.headers.get("Content-Type", "application/octet-stream")
                body = await resp.read()
                return web.Response(body=body, content_type=ctype, headers={"Cache-Control": "private, no-store"})
        except Exception as e:
            logger.warning("Failed to proxy media %s: %s", file_id, e)
            return web.Response(status=404)

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/webapp", serve_webapp)
    app.router.add_get("/api/likes", api_likes)
    app.router.add_post("/api/action", api_action)
    app.router.add_get("/api/media/{file_id}", api_media)
    return app