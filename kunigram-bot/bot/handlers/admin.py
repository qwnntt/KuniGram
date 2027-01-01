"""Admin handlers: /admin, /stats, /orders, /lookup, /grant_stars, /grant_premium, /revoke_premium."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..db import Database
from ..keyboards import admin_order_kb, admin_panel_kb
from ..server_adapter import ServerAdapter
from ..texts import order_line, profile_text, stats_text

log = logging.getLogger(__name__)
router = Router(name="admin")


def _is_admin(user_id: int | None, settings: Settings) -> bool:
    return user_id is not None and user_id in settings.admin_ids


@router.message(Command("admin", "stats"))
async def cmd_admin(message: Message, db: Database, settings: Settings) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    stats = await db.get_stats()
    await message.answer(stats_text(stats), reply_markup=admin_panel_kb())


@router.callback_query(F.data == "adm:stats")
async def cb_admin_stats(call: CallbackQuery, db: Database, settings: Settings) -> None:
    if not _is_admin(call.from_user.id, settings):
        await call.answer("Нет доступа", show_alert=True)
        return
    stats = await db.get_stats()
    if call.message:
        await call.message.edit_text(stats_text(stats), reply_markup=admin_panel_kb())
    await call.answer("Обновлено")


@router.message(Command("orders"))
async def cmd_orders(message: Message, db: Database, settings: Settings) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    pending = await db.list_pending_orders(limit=10)
    if not pending:
        await message.answer("⏳ Ожидающих заявок нет.")
        return
    for order in pending:
        user = await db.get_user(order.tg_id)
        await message.answer(
            order_line(order, user.phone if user else None),
            reply_markup=admin_order_kb(order.id),
        )


@router.callback_query(F.data == "adm:orders")
async def cb_admin_orders(call: CallbackQuery, db: Database, settings: Settings) -> None:
    if not _is_admin(call.from_user.id, settings):
        await call.answer("Нет доступа", show_alert=True)
        return
    pending = await db.list_pending_orders(limit=10)
    if not pending:
        await call.answer("Ожидающих заявок нет", show_alert=True)
        return
    if call.message:
        for order in pending:
            user = await db.get_user(order.tg_id)
            await call.message.answer(
                order_line(order, user.phone if user else None),
                reply_markup=admin_order_kb(order.id),
            )
    await call.answer()


@router.callback_query(F.data.startswith("adm:approve:"))
async def cb_approve_order(
    call: CallbackQuery,
    bot: Bot,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if not _is_admin(call.from_user.id, settings):
        await call.answer("Нет доступа", show_alert=True)
        return
    order_id = int(call.data.rsplit(":", 1)[1])
    try:
        order, user, fulfilled_now = await db.fulfill_order(order_id, note=f"approved by {call.from_user.id}")
    except KeyError:
        await call.answer("Заявка не найдена", show_alert=True)
        return
    if not fulfilled_now:
        await call.answer(f"Уже обработано ({order.status})", show_alert=True)
        return

    synced = False
    if order.item_type == "stars":
        synced = await adapter.sync_stars(user.tg_id, user.phone, order.amount, order.id)
    elif order.item_type == "premium" and user.premium_until is not None:
        synced = await adapter.sync_premium(
            user.tg_id, user.phone, order.amount, user.premium_until.isoformat(), order.id
        )
    if synced:
        await db.mark_order_synced(order.id, True)

    if call.message:
        await call.message.edit_text(order_line(order, user.phone) + "\n✅ <b>Выдано</b>")
    try:
        detail = (
            f"Начислено <b>{order.amount} ⭐</b> (баланс: {user.stars_balance} ⭐)."
            if order.item_type == "stars"
            else f"Premium активен до <b>{user.premium_until.strftime('%d.%m.%Y %H:%M UTC')}</b>."
        )
        await bot.send_message(user.tg_id, f"✅ <b>Заявка #{order.id} одобрена!</b>\n{detail}")
    except Exception as exc:
        log.warning("Failed to notify user %s: %s", user.tg_id, exc)
    await call.answer("Выдано!")


@router.callback_query(F.data.startswith("adm:reject:"))
async def cb_reject_order(
    call: CallbackQuery,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    if not _is_admin(call.from_user.id, settings):
        await call.answer("Нет доступа", show_alert=True)
        return
    order_id = int(call.data.rsplit(":", 1)[1])
    order = await db.reject_order(order_id, note=f"rejected by {call.from_user.id}")
    if order is None:
        await call.answer("Заявка не найдена", show_alert=True)
        return
    user = await db.get_user(order.tg_id)
    if call.message:
        await call.message.edit_text(order_line(order, user.phone if user else None) + "\n❌ <b>Отклонено</b>")
    if user:
        try:
            await bot.send_message(user.tg_id, f"❌ Заявка <b>#{order.id}</b> отклонена администратором.")
        except Exception as exc:
            log.warning("Failed to notify user %s: %s", user.tg_id, exc)
    await call.answer("Отклонено")


@router.message(Command("lookup"))
async def cmd_lookup(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    if not command.args:
        await message.answer("Использование: <code>/lookup &lt;+69XXXXX|tg_id&gt;</code>")
        return
    user = await db.resolve_user(command.args)
    if user is None:
        await message.answer("Пользователь не найден.")
        return
    await message.answer(profile_text(user, settings))


@router.message(Command("grant_stars"))
async def cmd_grant_stars(
    message: Message,
    command: CommandObject,
    bot: Bot,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    parts = (command.args or "").split()
    if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) <= 0:
        await message.answer("Использование: <code>/grant_stars &lt;+69XXXXX|tg_id&gt; &lt;число&gt;</code>")
        return
    user = await db.resolve_user(parts[0])
    if user is None:
        await message.answer("Пользователь не найден.")
        return
    amount = int(parts[1])
    updated = await db.grant_stars(user.tg_id, amount)
    order = await db.create_order(
        tg_id=user.tg_id,
        item_type="stars",
        item_id=f"admin_{amount}",
        amount=amount,
        price_xtr=0,
        payment_method="admin",
        status="fulfilled",
        note=f"granted by {message.from_user.id}",
    )
    if await adapter.sync_stars(user.tg_id, user.phone, amount, order.id):
        await db.mark_order_synced(order.id, True)
    await message.answer(f"✅ Начислено <b>{amount} ⭐</b> пользователю <code>{user.tg_id}</code>. Баланс: <b>{updated.stars_balance} ⭐</b>")
    try:
        await bot.send_message(user.tg_id, f"🎁 Тебе начислено <b>{amount} ⭐ KuniGram Stars</b>! Новый баланс: <b>{updated.stars_balance} ⭐</b>")
    except Exception:
        pass


@router.message(Command("grant_premium"))
async def cmd_grant_premium(
    message: Message,
    command: CommandObject,
    bot: Bot,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    parts = (command.args or "").split()
    if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) <= 0:
        await message.answer("Использование: <code>/grant_premium &lt;+69XXXXX|tg_id&gt; &lt;дни&gt;</code>")
        return
    user = await db.resolve_user(parts[0])
    if user is None:
        await message.answer("Пользователь не найден.")
        return
    days = int(parts[1])
    updated = await db.grant_premium(user.tg_id, days)
    order = await db.create_order(
        tg_id=user.tg_id,
        item_type="premium",
        item_id=f"admin_{days}d",
        amount=days,
        price_xtr=0,
        payment_method="admin",
        status="fulfilled",
        note=f"granted by {message.from_user.id}",
    )
    if updated.premium_until and await adapter.sync_premium(
        user.tg_id, user.phone, days, updated.premium_until.isoformat(), order.id
    ):
        await db.mark_order_synced(order.id, True)
    until = updated.premium_until.strftime("%d.%m.%Y %H:%M UTC") if updated.premium_until else "—"
    await message.answer(f"✅ Выдан Premium на <b>{days} дн.</b> пользователю <code>{user.tg_id}</code> (до <b>{until}</b>).")
    try:
        await bot.send_message(user.tg_id, f"👑 Тебе активирован <b>KuniGram Premium</b> на <b>{days} дн.</b> (до <b>{until}</b>)!")
    except Exception:
        pass


@router.message(Command("revoke_premium"))
async def cmd_revoke_premium(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        return
    if not command.args:
        await message.answer("Использование: <code>/revoke_premium &lt;+69XXXXX|tg_id&gt;</code>")
        return
    user = await db.resolve_user(command.args)
    if user is None:
        await message.answer("Пользователь не найден.")
        return
    await db.revoke_premium(user.tg_id)
    await message.answer(f"✅ Premium снят у пользователя <code>{user.tg_id}</code>.")
