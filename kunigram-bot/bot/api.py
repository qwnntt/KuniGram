"""Inbound REST Bridge API so owpengram-server can verify +69 numbers and push OTP codes."""

from __future__ import annotations

import hmac
import logging
from typing import Awaitable, Callable, Optional

from aiohttp import web

from .config import Settings
from .db import Database
from .phone import format_phone, normalize_phone
from .texts import otp_message_text

log = logging.getLogger(__name__)

OtpSender = Callable[[int, str], Awaitable[None]]


def _extract_token(request: web.Request) -> str:
    header_key = request.headers.get("X-API-Key", "").strip()
    if header_key:
        return header_key
    auth = request.headers.get("Authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _is_authorized(request: web.Request, secret: str) -> bool:
    if not secret:
        # Refuse protected bridge endpoints if BRIDGE_API_SECRET is unset.
        return False
    provided = _extract_token(request)
    if not provided:
        return False
    return hmac.compare_digest(provided, secret)


def create_bridge_app(
    db: Database,
    settings: Settings,
    send_otp_message: OtpSender,
) -> web.Application:
    """Create the aiohttp application for the bot <-> owpengram-server bridge."""

    @web.middleware
    async def auth_middleware(request: web.Request, handler):
        if request.path == "/health":
            return await handler(request)
        if not settings.bridge_api_secret:
            return web.json_response(
                {"error": "bridge_api_disabled", "detail": "Set BRIDGE_API_SECRET to enable API endpoints."},
                status=503,
            )
        if not _is_authorized(request, settings.bridge_api_secret):
            return web.json_response({"error": "unauthorized"}, status=401)
        return await handler(request)

    async def health(_request: web.Request) -> web.Response:
        stats = await db.get_stats()
        return web.json_response(
            {
                "ok": True,
                "issued_numbers": stats.issued_numbers,
                "total_users": stats.total_users,
            }
        )

    async def get_number(request: web.Request) -> web.Response:
        raw_phone = request.match_info["phone"]
        normalized = normalize_phone(raw_phone)
        if normalized is None:
            return web.json_response({"error": "invalid_phone", "expected": "+69 XXXXX"}, status=400)
        user = await db.get_user_by_phone(normalized)
        if user is None:
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response(
            {
                "phone": normalized,
                "formatted": format_phone(normalized),
                "owner_tg_id": user.tg_id,
                "stars_balance": user.stars_balance,
                "is_premium": user.is_premium,
                "premium_until": user.premium_until.isoformat() if user.premium_until else None,
            }
        )

    async def send_otp(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid_json"}, status=400)

        raw_phone = str(body.get("phone", ""))
        code = str(body.get("code", "")).strip()
        expires_in = int(body.get("expires_in", 300))

        normalized = normalize_phone(raw_phone)
        if normalized is None:
            return web.json_response({"error": "invalid_phone", "expected": "+69 XXXXX"}, status=400)
        if not code or len(code) > 16:
            return web.json_response({"error": "invalid_code"}, status=400)
        if expires_in <= 0 or expires_in > 3600:
            return web.json_response({"error": "invalid_expires_in"}, status=400)

        user = await db.get_user_by_phone(normalized)
        if user is None:
            return web.json_response({"error": "number_not_registered"}, status=404)

        otp_id = await db.record_otp(normalized, user.tg_id, code, expires_in=expires_in)
        try:
            await send_otp_message(user.tg_id, otp_message_text(normalized, code, expires_in))
        except Exception as exc:
            log.warning("Failed to deliver OTP #%s to tg_id=%s: %s", otp_id, user.tg_id, exc)
            return web.json_response(
                {"error": "delivery_failed", "otp_id": otp_id},
                status=502,
            )

        return web.json_response(
            {
                "ok": True,
                "otp_id": otp_id,
                "phone": normalized,
                "owner_tg_id": user.tg_id,
            }
        )

    async def fulfill_order(request: web.Request) -> web.Response:
        try:
            body = await request.json()
            order_id = int(body["order_id"])
        except Exception:
            return web.json_response({"error": "invalid_payload"}, status=400)
        note: Optional[str] = body.get("note")
        try:
            order, user, fulfilled_now = await db.fulfill_order(order_id, note=note)
        except KeyError:
            return web.json_response({"error": "order_not_found"}, status=404)
        return web.json_response(
            {
                "ok": True,
                "order_id": order.id,
                "status": order.status,
                "fulfilled_now": fulfilled_now,
                "stars_balance": user.stars_balance,
                "is_premium": user.is_premium,
                "premium_until": user.premium_until.isoformat() if user.premium_until else None,
            }
        )

    app = web.Application(middlewares=[auth_middleware])
    app.router.add_get("/health", health)
    app.router.add_get("/api/v1/numbers/{phone}", get_number)
    app.router.add_post("/api/v1/otp", send_otp)
    app.router.add_post("/api/v1/orders/fulfill", fulfill_order)
    return app
