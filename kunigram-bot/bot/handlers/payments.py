"""Payment handlers: Telegram Stars (XTR) invoices and manual admin orders."""

from __future__ import annotations

import logging
from typing import Optional, Tuple

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from ..config import Settings
from ..db import Database
from ..keyboards import admin_order_kb, back_to_menu_kb, checkout_choice_kb, invoice_pay_kb
from ..server_adapter import ServerAdapter
from ..texts import order_line

log = logging.getLogger(__name__)
router = Router(name="payments")


def _resolve_item(settings: Settings, item_type: str, item_id: str) -> Optional[Tuple[str, int, int, str]]:
    """Return (title, amount, price_xtr, description) or None."""
    if item_type == "stars":
        pack = settings.stars_packs.get(item_id)
        if pack is None:
            return None
        return (
            f"KuniGram {pack.stars} Stars",
            pack.stars,
            pack.price_xtr,
            f"Зачисление {pack.stars} Stars на твой аккаунт KuniGram.",
        )
    if item_type == "premium":
        plan = settings.premium_plans.get(item_id)
        if plan is None:
            return None
        return (
            f"KuniGram {plan.title}",
            plan.days,
            plan.price_xtr,
            f"Активация или продление KuniGram Premium на {plan.days} дн.",
        )
    return None


@router.callback_query(F.data.startswith("item:"))
async def cb_select_item(call: CallbackQuery, settings: Settings) -> None:
    parts = call.data.split(":", 2)
    if len(parts) != 3:
        await call.answer("Неверный товар", show_alert=True)
        return
    _, item_type, item_id = parts
    resolved = _resolve_item(settings, item_type, item_id)
    if resolved is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    title, _amount, price_xtr, description = resolved
    if call.message:
        await call.message.edit_text(
            f"🛒 <b>{title}</b>\n\n"
            f"{description}\n"
            f"Стоимость: <b>{price_xtr} Telegram Stars (XTR)</b>\n\n"
            "Выбери способ оплаты:",
            reply_markup=checkout_choice_kb(item_type, item_id, price_xtr),
        )
    await call.answer()


@router.callback_query(F.data.startswith("pay:xtr:"))
async def cb_pay_xtr(call: CallbackQuery, db: Database, settings: Settings) -> None:
    parts = call.data.split(":", 3)
    if len(parts) != 4:
        await call.answer("Некорректный запрос", show_alert=True)
        return
    _, _, item_type, item_id = parts
    resolved = _resolve_item(settings, item_type, item_id)
    if resolved is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    await db.upsert_user(call.from_user.id, call.from_user.username, call.from_user.first_name)
    title, _amount, price_xtr, description = resolved
    payload = f"kg:{item_type}:{item_id}:{call.from_user.id}"
    if call.message:
        await call.message.answer_invoice(
            title=title,
            description=description,
            payload=payload,
            currency="XTR",
            provider_token="",
            prices=[LabeledPrice(label=title, amount=price_xtr)],
            reply_markup=invoice_pay_kb(price_xtr),
        )
    await call.answer("Счёт выставлен")


@router.callback_query(F.data.startswith("pay:manual:"))
async def cb_pay_manual(
    call: CallbackQuery,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    parts = call.data.split(":", 3)
    if len(parts) != 4:
        await call.answer("Некорректный запрос", show_alert=True)
        return
    _, _, item_type, item_id = parts
    resolved = _resolve_item(settings, item_type, item_id)
    if resolved is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    user = await db.upsert_user(call.from_user.id, call.from_user.username, call.from_user.first_name)
    title, amount, price_xtr, _description = resolved
    order = await db.create_order(
        tg_id=user.tg_id,
        item_type=item_type,
        item_id=item_id,
        amount=amount,
        price_xtr=price_xtr,
        payment_method="manual",
        status="pending",
    )
    support = (
        f"\nСвязь для оплаты: @{settings.support_username}"
        if settings.support_username
        else ""
    )
    if call.message:
        await call.message.edit_text(
            f"📝 <b>Заявка #{order.id} создана!</b>\n\n"
            f"Товар: <b>{title}</b>\n"
            f"Сумма: <b>{price_xtr} XTR</b>\n"
            "Статус: ⏳ ожидает подтверждения администратором.\n"
            f"{support}\n\n"
            "Как только админ подтвердит заявку, уведомление придёт сюда.",
            reply_markup=back_to_menu_kb(),
        )
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(
                admin_id,
                "🆕 <b>Новая заявка на ручную выдачу</b>\n\n" + order_line(order, user.phone),
                reply_markup=admin_order_kb(order.id),
            )
        except Exception as exc:
            log.warning("Failed to notify admin %s: %s", admin_id, exc)
    await call.answer("Заявка отправлена")


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery, settings: Settings) -> None:
    parts = (query.invoice_payload or "").split(":")
    if len(parts) != 4 or parts[0] != "kg":
        await query.answer(ok=False, error_message="Некорректный платёж.")
        return
    _, item_type, item_id, _uid = parts
    resolved = _resolve_item(settings, item_type, item_id)
    if resolved is None:
        await query.answer(ok=False, error_message="Этот товар больше недоступен.")
        return
    _title, _amount, price_xtr, _desc = resolved
    if query.currency != "XTR" or query.total_amount != price_xtr:
        await query.answer(ok=False, error_message="Сумма платежа не совпадает.")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(
    message: Message,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if message.from_user is None or message.successful_payment is None:
        return
    payment = message.successful_payment
    parts = (payment.invoice_payload or "").split(":")
    if len(parts) != 4 or parts[0] != "kg":
        log.warning("Unexpected invoice payload: %r", payment.invoice_payload)
        return
    _, item_type, item_id, _uid = parts
    resolved = _resolve_item(settings, item_type, item_id)
    if resolved is None:
        log.error("Paid unknown item %s/%s charge=%s", item_type, item_id, payment.telegram_payment_charge_id)
        return
    title, amount, price_xtr, _desc = resolved
    await db.upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    order, user, applied_now = await db.record_xtr_payment_and_fulfill(
        tg_id=message.from_user.id,
        item_type=item_type,
        item_id=item_id,
        amount=amount,
        price_xtr=price_xtr,
        charge_id=payment.telegram_payment_charge_id,
    )
    if applied_now:
        synced = False
        if item_type == "stars":
            synced = await adapter.sync_stars(user.tg_id, user.phone, amount, order.id)
        elif item_type == "premium" and user.premium_until is not None:
            synced = await adapter.sync_premium(
                user.tg_id, user.phone, amount, user.premium_until.isoformat(), order.id
            )
        if synced:
            await db.mark_order_synced(order.id, True)

    if item_type == "stars":
        result_line = f"Новый баланс: <b>{user.stars_balance} ⭐</b>"
    else:
        until = user.premium_until.strftime("%d.%m.%Y %H:%M UTC") if user.premium_until else "—"
        result_line = f"Premium активен до: <b>{until}</b>"

    await message.answer(
        f"✅ <b>Оплата прошла успешно!</b>\n\n"
        f"Заказ: <b>#{order.id}</b> — {title}\n"
        f"{result_line}",
        reply_markup=back_to_menu_kb(),
    )
