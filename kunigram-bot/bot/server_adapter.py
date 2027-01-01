"""Adapter interface between KuniGram Bot and an owpengram-server backend.

When SERVER_API_URL is empty, StubServerAdapter is used so the bot works
standalone right away (issuing numbers, accepting XTR payments, storing balances,
and serving the inbound bridge REST API). When SERVER_API_URL is configured,
HttpOwpengramServerAdapter pushes user provisioning, Stars, and Premium grants
to the server via authenticated JSON endpoints.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Optional

import aiohttp

from .config import Settings

log = logging.getLogger(__name__)


class ServerAdapter(ABC):
    @abstractmethod
    async def provision_number(self, tg_id: int, phone: str) -> bool:
        """Register a newly issued +69 XXXXX number on the backend server."""

    @abstractmethod
    async def sync_stars(self, tg_id: int, phone: Optional[str], delta: int, order_id: int) -> bool:
        """Credit Stars to the user's backend account."""

    @abstractmethod
    async def sync_premium(self, tg_id: int, phone: Optional[str], days: int, premium_until_iso: str, order_id: int) -> bool:
        """Activate or extend Premium on the user's backend account."""

    async def close(self) -> None:
        return None


class StubServerAdapter(ServerAdapter):
    """Local stub adapter used until a live owpengram-server URL is configured."""

    async def provision_number(self, tg_id: int, phone: str) -> bool:
        log.info("[STUB] provision_number tg_id=%s phone=%s", tg_id, phone)
        return False

    async def sync_stars(self, tg_id: int, phone: Optional[str], delta: int, order_id: int) -> bool:
        log.info("[STUB] sync_stars tg_id=%s phone=%s delta=%s order_id=%s", tg_id, phone, delta, order_id)
        return False

    async def sync_premium(self, tg_id: int, phone: Optional[str], days: int, premium_until_iso: str, order_id: int) -> bool:
        log.info(
            "[STUB] sync_premium tg_id=%s phone=%s days=%s until=%s order_id=%s",
            tg_id, phone, days, premium_until_iso, order_id,
        )
        return False


class HttpOwpengramServerAdapter(ServerAdapter):
    """REST client for pushing KuniGram Bot events to owpengram-server."""

    def __init__(self, base_url: str, api_token: str, timeout_seconds: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            headers = {"Content-Type": "application/json"}
            if self.api_token:
                headers["Authorization"] = f"Bearer {self.api_token}"
            self._session = aiohttp.ClientSession(headers=headers, timeout=self.timeout)
        return self._session

    async def _post(self, path: str, payload: dict) -> bool:
        url = f"{self.base_url}{path}"
        try:
            session = await self._get_session()
            async with session.post(url, json=payload) as resp:
                if 200 <= resp.status < 300:
                    return True
                body = await resp.text()
                log.warning("Server adapter POST %s returned %s: %s", path, resp.status, body[:300])
                return False
        except aiohttp.ClientError as exc:
            log.warning("Server adapter POST %s failed: %s", path, exc)
            return False

    async def provision_number(self, tg_id: int, phone: str) -> bool:
        return await self._post(
            "/internal/kunigram/users",
            {"tg_id": tg_id, "phone": phone},
        )

    async def sync_stars(self, tg_id: int, phone: Optional[str], delta: int, order_id: int) -> bool:
        return await self._post(
            "/internal/kunigram/stars",
            {"tg_id": tg_id, "phone": phone, "delta": delta, "order_id": order_id},
        )

    async def sync_premium(self, tg_id: int, phone: Optional[str], days: int, premium_until_iso: str, order_id: int) -> bool:
        return await self._post(
            "/internal/kunigram/premium",
            {
                "tg_id": tg_id,
                "phone": phone,
                "days": days,
                "premium_until": premium_until_iso,
                "order_id": order_id,
            },
        )

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None


def build_server_adapter(settings: Settings) -> ServerAdapter:
    if settings.server_api_url:
        log.info("Using HttpOwpengramServerAdapter -> %s", settings.server_api_url)
        return HttpOwpengramServerAdapter(settings.server_api_url, settings.server_api_token)
    log.info("SERVER_API_URL is empty; using StubServerAdapter")
    return StubServerAdapter()
