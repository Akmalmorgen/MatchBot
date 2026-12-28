import hashlib
import hmac
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any
from urllib.parse import parse_qsl

import aiohttp
from aiohttp import web
from aiogram import Bot

import config
import db
from locales import t, translate_text, country_label
from keyboards import dm_url_inline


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
    user_json = pairs.get("user")
    if not user_json:
        return None
    try:
        return json.loads(user_json)
    except Exception:
        return None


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

    async def health(request: web.Request) -> web.Response:
        return web.Response(text="OK", status=200)

    async def serve_webapp(request: web.Request) -> web.Response:
        return web.Response(text=webapp_html.read_text(encoding="utf-8"), content_type="text/html")

    async def api_likes(request: web.Request) -> web.Response:
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        tg_user = verify_telegram_init_data(init_data)
        if not tg_user:
            return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
        user = await db.get_user(int(tg_user["id"]))
        if not user or not db.is_user_vip(user):
            return web.json_response({"ok": False, "error": "VIP required"}, status=403)
        v_lang = user.get("lang") or "ru"
        rows = await db.get_incoming_likes(user["user_id"])
        items = []
        for r in rows:
            t_lang = r.get("lang") or "ru"
            bio = await translate_text(r.get("bio") or "", t_lang, v_lang)
            city = await translate_text(r.get("city") or "", t_lang, v_lang) if r.get("city") else ""
            c_txt = country_label(r.get("country_code") or "RU", v_lang)
            loc = f"{c_txt}, {city}" if city else c_txt
            msg_txt = await translate_text(r.get("message_text") or "", t_lang, v_lang) if r.get("message_text") else ""
            is_vip = bool(r.get("is_lifetime_vip")) or (
                r.get("vip_until") is not None and r["vip_until"].replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)
            )
            items.append({
                "user_id": r["user_id"],
                "name": r.get("name") or "User",
                "age": r.get("age") or "?",
                "gender": r.get("gender") or "male",
                "is_verified": bool(r.get("is_verified")),
                "is_vip": is_vip,
                "location": loc,
                "online_status": _online_text(r.get("last_active_at"), v_lang),
                "bio": bio,
                "message_text": msg_txt,
                "media_type": r.get("media_type"),
                "media_file_id": r.get("media_file_id"),
                "photo_file_id": r.get("photo_file_id"),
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
        payload = await request.json()
        other_id = int(payload.get("viewer_id", 0))
        action = payload.get("action")
        if not other_id or action not in ("match", "skip", "report"):
            return web.json_response({"ok": False, "error": "Bad request"}, status=400)

        await db.mark_like_seen(other_id, me["user_id"])
        is_match = False
        if action == "match":
            is_match = await db.record_interaction(me["user_id"], other_id, "like")
            other = await db.get_user(other_id)
            if other and is_match:
                if other.get("username"):
                    try:
                        await bot.send_message(
                            me["user_id"],
                            t(me.get("lang") or "ru", "match_msg", name=other.get("name"), age=other.get("age")),
                            reply_markup=dm_url_inline(t(me.get("lang") or "ru", "btn_write_dm"), other["username"]),
                        )
                    except Exception:
                        pass
                if me.get("username"):
                    try:
                        await bot.send_message(
                            other_id,
                            t(other.get("lang") or "ru", "match_msg", name=me.get("name"), age=me.get("age")),
                            reply_markup=dm_url_inline(t(other.get("lang") or "ru", "btn_write_dm"), me["username"]),
                        )
                    except Exception:
                        pass
        elif action == "report":
            await db.add_report(me["user_id"], other_id, "Жалоба из Mini App")

        return web.json_response({"ok": True, "is_match": is_match})

    async def api_media(request: web.Request) -> web.StreamResponse:
        file_id = request.match_info["file_id"]
        try:
            tg_file = await bot.get_file(file_id)
            file_url = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{tg_file.file_path}"
            async with aiohttp.ClientSession() as session:
                async with session.get(file_url) as resp:
                    if resp.status != 200:
                        return web.Response(status=404)
                    ctype = resp.headers.get("Content-Type", "application/octet-stream")
                    body = await resp.read()
                    return web.Response(body=body, content_type=ctype, headers={"Cache-Control": "public, max-age=3600"})
        except Exception:
            return web.Response(status=404)

    app.router.add_get("/health", health)
    app.router.add_get("/webapp", serve_webapp)
    app.router.add_get("/api/likes", api_likes)
    app.router.add_post("/api/action", api_action)
    app.router.add_get("/api/media/{file_id}", api_media)
    return app