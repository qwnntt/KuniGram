"""Async SQLite storage for users, +69 XXXXX numbers, orders, payments, and OTP codes."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

import aiosqlite

from .phone import generate_candidate_phone, normalize_phone

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    tg_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    phone TEXT UNIQUE,
    stars_balance INTEGER NOT NULL DEFAULT 0,
    premium_until TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER NOT NULL REFERENCES users(tg_id) ON DELETE CASCADE,
    item_type TEXT NOT NULL CHECK (item_type IN ('stars', 'premium')),
    item_id TEXT NOT NULL,
    amount INTEGER NOT NULL,              -- stars count or premium days
    price_xtr INTEGER NOT NULL,
    payment_method TEXT NOT NULL CHECK (payment_method IN ('xtr', 'manual', 'admin')),
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'fulfilled', 'rejected')),
    telegram_payment_charge_id TEXT UNIQUE,
    server_synced INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS otp_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT NOT NULL,
    tg_id INTEGER NOT NULL REFERENCES users(tg_id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    expires_in INTEGER NOT NULL DEFAULT 300,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_phone ON users(phone);
CREATE INDEX IF NOT EXISTS idx_orders_tg_id ON orders(tg_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_otp_phone ON otp_log(phone, id DESC);
"""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class UserRecord:
    tg_id: int
    username: Optional[str]
    first_name: Optional[str]
    phone: Optional[str]
    stars_balance: int
    premium_until: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    @property
    def is_premium(self) -> bool:
        return self.premium_until is not None and self.premium_until > _utcnow()


@dataclass(frozen=True)
class OrderRecord:
    id: int
    tg_id: int
    item_type: str
    item_id: str
    amount: int
    price_xtr: int
    payment_method: str
    status: str
    telegram_payment_charge_id: Optional[str]
    server_synced: bool
    note: Optional[str]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class StatsRecord:
    total_users: int
    issued_numbers: int
    premium_users: int
    total_stars_sold: int
    total_revenue_xtr: int
    pending_orders: int


class Database:
    """Async SQLite repository enforcing 1 free +69 XXXXX number per Telegram user."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    @staticmethod
    def _row_to_user(row: aiosqlite.Row) -> UserRecord:
        return UserRecord(
            tg_id=int(row["tg_id"]),
            username=row["username"],
            first_name=row["first_name"],
            phone=row["phone"],
            stars_balance=int(row["stars_balance"]),
            premium_until=_parse_iso(row["premium_until"]),
            created_at=_parse_iso(row["created_at"]) or _utcnow(),
            updated_at=_parse_iso(row["updated_at"]) or _utcnow(),
        )

    @staticmethod
    def _row_to_order(row: aiosqlite.Row) -> OrderRecord:
        return OrderRecord(
            id=int(row["id"]),
            tg_id=int(row["tg_id"]),
            item_type=row["item_type"],
            item_id=row["item_id"],
            amount=int(row["amount"]),
            price_xtr=int(row["price_xtr"]),
            payment_method=row["payment_method"],
            status=row["status"],
            telegram_payment_charge_id=row["telegram_payment_charge_id"],
            server_synced=bool(row["server_synced"]),
            note=row["note"],
            created_at=_parse_iso(row["created_at"]) or _utcnow(),
            updated_at=_parse_iso(row["updated_at"]) or _utcnow(),
        )

    async def upsert_user(
        self,
        tg_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> UserRecord:
        now = _iso(_utcnow())
        perm_until = "2099-12-31T23:59:59+00:00"
        await self.conn.execute(
            """
            INSERT INTO users (tg_id, username, first_name, premium_until, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(tg_id) DO UPDATE SET
                username = COALESCE(excluded.username, users.username),
                first_name = COALESCE(excluded.first_name, users.first_name),
                premium_until = COALESCE(users.premium_until, excluded.premium_until),
                updated_at = excluded.updated_at
            """,
            (tg_id, username, first_name, perm_until, now, now),
        )
        await self.conn.commit()
        user = await self.get_user(tg_id)
        assert user is not None
        return user

    async def get_user(self, tg_id: int) -> Optional[UserRecord]:
        async with self.conn.execute(
            "SELECT * FROM users WHERE tg_id = ?", (tg_id,)
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_user(row) if row else None

    async def get_user_by_phone(self, raw_phone: str) -> Optional[UserRecord]:
        normalized = normalize_phone(raw_phone)
        if not normalized:
            return None
        async with self.conn.execute(
            "SELECT * FROM users WHERE phone = ?", (normalized,)
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_user(row) if row else None

    async def resolve_user(self, identifier: str) -> Optional[UserRecord]:
        """Resolve a user either by +69 XXXXX phone number or numeric Telegram ID."""
        cleaned = identifier.strip()
        phone = normalize_phone(cleaned)
        if phone is not None:
            return await self.get_user_by_phone(phone)
        if cleaned.isdigit():
            return await self.get_user(int(cleaned))
        return None

    async def issue_free_number(
        self,
        tg_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        max_attempts: int = 50,
    ) -> Tuple[UserRecord, bool]:
        """Issue 1 free unique +69 XXXXX number for a user.

        Returns (user_record, created_now). If the user already owns a number,
        returns their existing number with created_now=False.
        """
        existing = await self.upsert_user(tg_id, username=username, first_name=first_name)
        if existing.phone:
            return existing, False

        now = _iso(_utcnow())
        for _ in range(max_attempts):
            candidate = generate_candidate_phone()
            try:
                cur = await self.conn.execute(
                    """
                    UPDATE users
                    SET phone = ?, updated_at = ?
                    WHERE tg_id = ? AND phone IS NULL
                    """,
                    (candidate, now, tg_id),
                )
                await self.conn.commit()
                user = await self.get_user(tg_id)
                assert user is not None
                if cur.rowcount == 0:
                    return user, False
                return user, True
            except sqlite3.IntegrityError:
                await self.conn.rollback()
                continue
        raise RuntimeError("Could not allocate a unique +69 XXXXX number (pool exhausted?)")

    async def grant_stars(self, tg_id: int, amount: int) -> UserRecord:
        if amount <= 0:
            raise ValueError("Stars amount must be positive")
        now = _iso(_utcnow())
        await self.conn.execute(
            """
            UPDATE users
            SET stars_balance = stars_balance + ?, updated_at = ?
            WHERE tg_id = ?
            """,
            (amount, now, tg_id),
        )
        await self.conn.commit()
        user = await self.get_user(tg_id)
        if user is None:
            raise KeyError(f"User {tg_id} not found")
        return user

    async def grant_premium(self, tg_id: int, days: int) -> UserRecord:
        if days <= 0:
            raise ValueError("Premium days must be positive")
        user = await self.get_user(tg_id)
        if user is None:
            raise KeyError(f"User {tg_id} not found")
        now_dt = _utcnow()
        base = user.premium_until if (user.premium_until and user.premium_until > now_dt) else now_dt
        new_until = base + timedelta(days=days)
        await self.conn.execute(
            """
            UPDATE users
            SET premium_until = ?, updated_at = ?
            WHERE tg_id = ?
            """,
            (_iso(new_until), _iso(now_dt), tg_id),
        )
        await self.conn.commit()
        updated = await self.get_user(tg_id)
        assert updated is not None
        return updated

    async def revoke_premium(self, tg_id: int) -> UserRecord:
        now = _iso(_utcnow())
        await self.conn.execute(
            "UPDATE users SET premium_until = NULL, updated_at = ? WHERE tg_id = ?",
            (now, tg_id),
        )
        await self.conn.commit()
        user = await self.get_user(tg_id)
        if user is None:
            raise KeyError(f"User {tg_id} not found")
        return user

    async def create_order(
        self,
        tg_id: int,
        item_type: str,
        item_id: str,
        amount: int,
        price_xtr: int,
        payment_method: str,
        status: str = "pending",
        telegram_payment_charge_id: Optional[str] = None,
        note: Optional[str] = None,
    ) -> OrderRecord:
        now = _iso(_utcnow())
        cur = await self.conn.execute(
            """
            INSERT INTO orders (
                tg_id, item_type, item_id, amount, price_xtr,
                payment_method, status, telegram_payment_charge_id,
                server_synced, note, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                tg_id,
                item_type,
                item_id,
                amount,
                price_xtr,
                payment_method,
                status,
                telegram_payment_charge_id,
                note,
                now,
                now,
            ),
        )
        await self.conn.commit()
        order = await self.get_order(int(cur.lastrowid))
        assert order is not None
        return order

    async def get_order(self, order_id: int) -> Optional[OrderRecord]:
        async with self.conn.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_order(row) if row else None

    async def get_order_by_charge_id(self, charge_id: str) -> Optional[OrderRecord]:
        async with self.conn.execute(
            "SELECT * FROM orders WHERE telegram_payment_charge_id = ?", (charge_id,)
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_order(row) if row else None

    async def list_pending_orders(self, limit: int = 20) -> List[OrderRecord]:
        async with self.conn.execute(
            "SELECT * FROM orders WHERE status = 'pending' ORDER BY id ASC LIMIT ?",
            (limit,),
        ) as cur:
            rows = await cur.fetchall()
        return [self._row_to_order(r) for r in rows]

    async def list_user_orders(self, tg_id: int, limit: int = 10) -> List[OrderRecord]:
        async with self.conn.execute(
            "SELECT * FROM orders WHERE tg_id = ? ORDER BY id DESC LIMIT ?",
            (tg_id, limit),
        ) as cur:
            rows = await cur.fetchall()
        return [self._row_to_order(r) for r in rows]

    async def record_xtr_payment_and_fulfill(
        self,
        tg_id: int,
        item_type: str,
        item_id: str,
        amount: int,
        price_xtr: int,
        charge_id: str,
    ) -> Tuple[OrderRecord, UserRecord, bool]:
        """Atomically record a Telegram Stars (XTR) payment and apply entitlements.

        Idempotent on charge_id: returns (order, user, applied_now).
        """
        existing = await self.get_order_by_charge_id(charge_id)
        if existing is not None:
            user = await self.get_user(tg_id)
            assert user is not None
            return existing, user, False

        now_dt = _utcnow()
        now = _iso(now_dt)
        try:
            cur = await self.conn.execute(
                """
                INSERT INTO orders (
                    tg_id, item_type, item_id, amount, price_xtr,
                    payment_method, status, telegram_payment_charge_id,
                    server_synced, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 'xtr', 'fulfilled', ?, 0, ?, ?)
                """,
                (tg_id, item_type, item_id, amount, price_xtr, charge_id, now, now),
            )
            order_id = int(cur.lastrowid)
            if item_type == "stars":
                await self.conn.execute(
                    "UPDATE users SET stars_balance = stars_balance + ?, updated_at = ? WHERE tg_id = ?",
                    (amount, now, tg_id),
                )
            elif item_type == "premium":
                user = await self.get_user(tg_id)
                if user is None:
                    raise KeyError(f"User {tg_id} not found")
                base = user.premium_until if (user.premium_until and user.premium_until > now_dt) else now_dt
                new_until = base + timedelta(days=amount)
                await self.conn.execute(
                    "UPDATE users SET premium_until = ?, updated_at = ? WHERE tg_id = ?",
                    (_iso(new_until), now, tg_id),
                )
            else:
                raise ValueError(f"Unknown item_type: {item_type}")
            await self.conn.commit()
        except sqlite3.IntegrityError:
            await self.conn.rollback()
            existing = await self.get_order_by_charge_id(charge_id)
            user = await self.get_user(tg_id)
            assert existing is not None and user is not None
            return existing, user, False

        order = await self.get_order(order_id)
        user = await self.get_user(tg_id)
        assert order is not None and user is not None
        return order, user, True

    async def fulfill_order(self, order_id: int, note: Optional[str] = None) -> Tuple[OrderRecord, UserRecord, bool]:
        """Fulfill a pending order once. Returns (order, user, fulfilled_now)."""
        order = await self.get_order(order_id)
        if order is None:
            raise KeyError(f"Order {order_id} not found")
        if order.status != "pending":
            user = await self.get_user(order.tg_id)
            assert user is not None
            return order, user, False

        now = _iso(_utcnow())
        cur = await self.conn.execute(
            """
            UPDATE orders
            SET status = 'fulfilled', note = COALESCE(?, note), updated_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (note, now, order_id),
        )
        if cur.rowcount == 0:
            await self.conn.rollback()
            latest = await self.get_order(order_id)
            user = await self.get_user(order.tg_id)
            assert latest is not None and user is not None
            return latest, user, False

        if order.item_type == "stars":
            await self.conn.execute(
                "UPDATE users SET stars_balance = stars_balance + ?, updated_at = ? WHERE tg_id = ?",
                (order.amount, now, order.tg_id),
            )
        elif order.item_type == "premium":
            user = await self.get_user(order.tg_id)
            assert user is not None
            now_dt = _utcnow()
            base = user.premium_until if (user.premium_until and user.premium_until > now_dt) else now_dt
            await self.conn.execute(
                "UPDATE users SET premium_until = ?, updated_at = ? WHERE tg_id = ?",
                (_iso(base + timedelta(days=order.amount)), now, order.tg_id),
            )
        await self.conn.commit()
        updated_order = await self.get_order(order_id)
        updated_user = await self.get_user(order.tg_id)
        assert updated_order is not None and updated_user is not None
        return updated_order, updated_user, True

    async def reject_order(self, order_id: int, note: Optional[str] = None) -> Optional[OrderRecord]:
        now = _iso(_utcnow())
        await self.conn.execute(
            """
            UPDATE orders
            SET status = 'rejected', note = COALESCE(?, note), updated_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (note, now, order_id),
        )
        await self.conn.commit()
        return await self.get_order(order_id)

    async def mark_order_synced(self, order_id: int, synced: bool = True) -> None:
        now = _iso(_utcnow())
        await self.conn.execute(
            "UPDATE orders SET server_synced = ?, updated_at = ? WHERE id = ?",
            (1 if synced else 0, now, order_id),
        )
        await self.conn.commit()

    async def record_otp(self, phone: str, tg_id: int, code: str, expires_in: int = 300) -> int:
        normalized = normalize_phone(phone)
        if not normalized:
            raise ValueError(f"Invalid KuniGram phone: {phone}")
        now = _iso(_utcnow())
        cur = await self.conn.execute(
            """
            INSERT INTO otp_log (phone, tg_id, code, expires_in, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (normalized, tg_id, code.strip(), expires_in, now),
        )
        await self.conn.commit()
        return int(cur.lastrowid)

    async def get_stats(self) -> StatsRecord:
        now = _iso(_utcnow())
        async with self.conn.execute("SELECT COUNT(*) FROM users") as cur:
            total_users = int((await cur.fetchone())[0])
        async with self.conn.execute("SELECT COUNT(*) FROM users WHERE phone IS NOT NULL") as cur:
            issued_numbers = int((await cur.fetchone())[0])
        async with self.conn.execute(
            "SELECT COUNT(*) FROM users WHERE premium_until IS NOT NULL AND premium_until > ?",
            (now,),
        ) as cur:
            premium_users = int((await cur.fetchone())[0])
        async with self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM orders WHERE item_type = 'stars' AND status = 'fulfilled'"
        ) as cur:
            total_stars_sold = int((await cur.fetchone())[0])
        async with self.conn.execute(
            "SELECT COALESCE(SUM(price_xtr), 0) FROM orders WHERE payment_method = 'xtr' AND status = 'fulfilled'"
        ) as cur:
            total_revenue_xtr = int((await cur.fetchone())[0])
        async with self.conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'pending'") as cur:
            pending_orders = int((await cur.fetchone())[0])

        return StatsRecord(
            total_users=total_users,
            issued_numbers=issued_numbers,
            premium_users=premium_users,
            total_stars_sold=total_stars_sold,
            total_revenue_xtr=total_revenue_xtr,
            pending_orders=pending_orders,
        )
