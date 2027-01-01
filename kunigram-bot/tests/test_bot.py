"""Unit and integration tests for kunigram-bot."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.api import create_bridge_app
from bot.config import Settings
from bot.db import Database
from bot.phone import (
    format_phone,
    generate_candidate_phone,
    is_kunigram_phone,
    normalize_phone,
)
from bot.server_adapter import StubServerAdapter


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+69 12345", "6912345"),
        ("6912345", "6912345"),
        ("+69-00001", "6900001"),
        ("69 99999", "6999999"),
        ("+69 1234", None),
        ("+69 123456", None),
        ("+690 12345", None),
        ("+7 999 123 45 67", None),
        ("+0 6301 2004", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected
    assert is_kunigram_phone(raw) is (expected is not None)


def test_format_and_generate_phone():
    for _ in range(100):
        cand = generate_candidate_phone()
        assert len(cand) == 7
        assert cand.startswith("69")
        assert cand.isdigit()
        assert format_phone(cand) == f"+69 {cand[2:]}"


@pytest.mark.asyncio
async def test_one_free_number_per_user_and_uniqueness(tmp_path: Path):
    db = Database(tmp_path / "test.db")
    await db.connect()
    try:
        u1, created1 = await db.issue_free_number(1001, username="alice", first_name="Alice")
        assert created1 is True
        assert u1.phone is not None and is_kunigram_phone(u1.phone)

        u1_again, created_again = await db.issue_free_number(1001, username="alice2", first_name="Alice")
        assert created_again is False
        assert u1_again.phone == u1.phone

        u2, created2 = await db.issue_free_number(1002, username="bob", first_name="Bob")
        assert created2 is True
        assert u2.phone != u1.phone

        found = await db.get_user_by_phone(format_phone(u1.phone))
        assert found is not None and found.tg_id == 1001

        resolved = await db.resolve_user(format_phone(u2.phone))
        assert resolved is not None and resolved.tg_id == 1002
        assert (await db.resolve_user("1001")).tg_id == 1001
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_xtr_payment_idempotency_and_premium_extension(tmp_path: Path):
    db = Database(tmp_path / "pay.db")
    await db.connect()
    try:
        await db.issue_free_number(2001, username="charlie", first_name="Charlie")

        order1, user1, applied1 = await db.record_xtr_payment_and_fulfill(
            tg_id=2001,
            item_type="stars",
            item_id="stars_250",
            amount=250,
            price_xtr=225,
            charge_id="chg_abc",
        )
        assert applied1 is True
        assert user1.stars_balance == 250

        # Duplicate webhook with the same charge_id must NOT double-credit
        order_dup, user_dup, applied_dup = await db.record_xtr_payment_and_fulfill(
            tg_id=2001,
            item_type="stars",
            item_id="stars_250",
            amount=250,
            price_xtr=225,
            charge_id="chg_abc",
        )
        assert applied_dup is False
        assert order_dup.id == order1.id
        assert user_dup.stars_balance == 250

        _, user_p1, ok1 = await db.record_xtr_payment_and_fulfill(
            tg_id=2001,
            item_type="premium",
            item_id="prem_1m",
            amount=30,
            price_xtr=150,
            charge_id="chg_p1",
        )
        assert ok1 is True and user_p1.is_premium
        first_until = user_p1.premium_until

        _, user_p2, ok2 = await db.record_xtr_payment_and_fulfill(
            tg_id=2001,
            item_type="premium",
            item_id="prem_3m",
            amount=90,
            price_xtr=400,
            charge_id="chg_p2",
        )
        assert ok2 is True
        assert (user_p2.premium_until - first_until).days == 90

        stats = await db.get_stats()
        assert stats.total_users == 1
        assert stats.issued_numbers == 1
        assert stats.premium_users == 1
        assert stats.total_stars_sold == 250
        assert stats.total_revenue_xtr == 225 + 150 + 400
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_manual_order_fulfill_and_reject(tmp_path: Path):
    db = Database(tmp_path / "manual.db")
    await db.connect()
    try:
        await db.issue_free_number(3001)
        pending = await db.create_order(
            tg_id=3001,
            item_type="stars",
            item_id="stars_100",
            amount=100,
            price_xtr=95,
            payment_method="manual",
            status="pending",
        )
        assert len(await db.list_pending_orders()) == 1

        order, user, done = await db.fulfill_order(pending.id, note="ok")
        assert done is True and order.status == "fulfilled" and user.stars_balance == 100

        # Calling fulfill twice must be a no-op
        order2, user2, done2 = await db.fulfill_order(pending.id, note="again")
        assert done2 is False and user2.stars_balance == 100 and order2.status == "fulfilled"
        assert len(await db.list_pending_orders()) == 0
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_stub_server_adapter():
    adapter = StubServerAdapter()
    assert await adapter.provision_number(1, "6912345") is False
    assert await adapter.sync_stars(1, "6912345", 50, 1) is False
    assert await adapter.sync_premium(1, "6912345", 30, "2027-01-01T00:00:00+00:00", 2) is False
    await adapter.close()


@pytest.mark.asyncio
async def test_bridge_api_auth_lookup_and_otp(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    await db.connect()
    user, _ = await db.issue_free_number(4001, username="dave", first_name="Dave")
    assert user.phone is not None

    pending = await db.create_order(
        tg_id=4001,
        item_type="stars",
        item_id="stars_50",
        amount=50,
        price_xtr=50,
        payment_method="manual",
    )

    settings = Settings(
        bot_token="123:TEST",
        admin_ids=(4001,),
        db_path=tmp_path / "api.db",
        bridge_api_secret="top-secret-key",
    )
    otp_sender = AsyncMock()
    app = create_bridge_app(db, settings, otp_sender)

    try:
        async with TestClient(TestServer(app)) as client:
            # /health is public
            r = await client.get("/health")
            assert r.status == 200
            data = await r.json()
            assert data["ok"] is True and data["issued_numbers"] == 1

            # Protected endpoint rejects missing/wrong key
            assert (await client.get(f"/api/v1/numbers/{user.phone}")).status == 401
            assert (
                await client.get(
                    f"/api/v1/numbers/{user.phone}",
                    headers={"X-API-Key": "wrong"},
                )
            ).status == 401

            # Valid lookup
            r = await client.get(
                f"/api/v1/numbers/{user.phone}",
                headers={"Authorization": "Bearer top-secret-key"},
            )
            assert r.status == 200
            info = await r.json()
            assert info["owner_tg_id"] == 4001
            assert info["formatted"] == format_phone(user.phone)

            # OTP delivery
            r = await client.post(
                "/api/v1/otp",
                headers={"X-API-Key": "top-secret-key"},
                json={"phone": format_phone(user.phone), "code": "77412", "expires_in": 180},
            )
            assert r.status == 200
            otp_sender.assert_awaited_once()
            sent_tg_id, sent_text = otp_sender.call_args.args
            assert sent_tg_id == 4001
            assert "77412" in sent_text
            assert format_phone(user.phone) in sent_text

            # Invalid phone returns 400
            r = await client.post(
                "/api/v1/otp",
                headers={"X-API-Key": "top-secret-key"},
                json={"phone": "+79991234567", "code": "12345"},
            )
            assert r.status == 400

            # Order fulfillment via bridge API
            r = await client.post(
                "/api/v1/orders/fulfill",
                headers={"X-API-Key": "top-secret-key"},
                json={"order_id": pending.id, "note": "bridge test"},
            )
            assert r.status == 200
            res = await r.json()
            assert res["fulfilled_now"] is True and res["stars_balance"] == 50
    finally:
        await db.close()
