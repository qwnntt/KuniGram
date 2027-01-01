"""Polished Russian HTML templates for KuniGram Bot."""

from __future__ import annotations

from html import escape
from typing import Iterable, Optional

from .config import Settings
from .db import OrderRecord, StatsRecord, UserRecord
from .phone import format_phone


def _fmt_date(dt) -> str:
    return dt.strftime("%d.%m.%Y %H:%M UTC")


def welcome_text(user: UserRecord, settings: Settings) -> str:
    greeting = escape(user.first_name or "друг")
    if user.phone:
        number_line = f"📱 Твой номер: <code>{format_phone(user.phone)}</code>"
    else:
        number_line = "📱 Номер ещё не получен — забери <b>1 бесплатный номер +69</b>!"
    return (
        f"👋 Привет, <b>{greeting}</b>!\n\n"
        "Добро пожаловать в <b>KuniGram</b> — приватный мессенджер на MTProto.\n"
        f"{number_line}\n\n"
        "Здесь ты можешь:\n"
        "• Получить 1 бесплатный 5-значный номер с кодом <b>+69</b>\n"
        "• Получать коды входа прямо в этот чат\n"
        "• Купить <b>KuniGram Stars</b> и <b>Premium</b> за Telegram Stars или заявку"
    )


def number_issued_text(user: UserRecord, created_now: bool, settings: Settings) -> str:
    assert user.phone is not None
    formatted = format_phone(user.phone)
    header = (
        "🎉 <b>Твой бесплатный номер KuniGram готов!</b>"
        if created_now
        else "📱 <b>У тебя уже есть номер KuniGram</b>"
    )
    extra = (
        ""
        if created_now
        else "\n<i>Лимит: 1 бесплатный номер на один Telegram-аккаунт.</i>\n"
    )
    return (
        f"{header}\n\n"
        f"Номер: <code>{formatted}</code>\n"
        f"Сервер: <code>{escape(settings.server_public_address)}</code>\n"
        f"{extra}\n"
        "<b>Как войти:</b>\n"
        "1. Открой приложение <b>KuniGram</b>\n"
        "2. Введи номер <code>" + formatted + "</code>\n"
        "3. Код подтверждения придёт сюда автоматически"
    )


def profile_text(user: UserRecord, settings: Settings) -> str:
    phone_str = f"<code>{format_phone(user.phone)}</code>" if user.phone else "не выдан"
    if user.is_premium and user.premium_until is not None:
        if user.premium_until.year >= 2099:
            prem_str = "👑 <b>Навсегда (бесплатно)</b>"
        else:
            prem_str = f"⭐️ Активен до <b>{_fmt_date(user.premium_until)}</b>"
    else:
        prem_str = "нет"
    return (
        "👤 <b>Профиль KuniGram</b>\n\n"
        f"Telegram ID: <code>{user.tg_id}</code>\n"
        f"Номер: {phone_str}\n"
        f"Баланс Stars: <b>{user.stars_balance} ⭐</b>\n"
        f"Premium: {prem_str}\n"
        f"Сервер: <code>{escape(settings.server_public_address)}</code>"
    )


def stars_shop_text(user: UserRecord) -> str:
    return (
        "⭐ <b>Магазин KuniGram Stars</b>\n\n"
        f"Текущий баланс: <b>{user.stars_balance} ⭐</b>\n"
        "Курс: <b>1 Telegram Star (XTR) = 20 KuniGram Stars</b>\n\n"
        "Выбери пакет — оплата происходит мгновенно через <b>Telegram Stars (XTR)</b> "
        "либо через заявку администратору."
    )


def premium_shop_text(user: UserRecord) -> str:
    return (
        "👑 <b>KuniGram Premium</b>\n\n"
        "Статус: <b>активен навсегда (бесплатно для всех пользователей!)</b> 🎉\n\n"
        "Дополнительная оплата не требуется — просто зайди в KuniGram под своим номером <b>+69</b>."
    )


def help_text(settings: Settings) -> str:
    support = (
        f"\nПоддержка: @{escape(settings.support_username)}"
        if settings.support_username
        else ""
    )
    return (
        "ℹ️ <b>Помощь по KuniGram</b>\n\n"
        "• <b>1 бесплатный номер +69 XXXXX</b> выдаётся один раз на аккаунт.\n"
        "• Коды входа в приложение приходят прямо в этот бот.\n"
        "• Оплата <b>Telegram Stars (XTR)</b> зачисляет Stars/Premium автоматически.\n"
        "• Если нужна ручная оплата — нажми «Заявка админу» в карточке товара.\n"
        f"• Сервер приложения: <code>{escape(settings.server_public_address)}</code>"
        f"{support}"
    )


def order_line(order: OrderRecord, user_phone: Optional[str] = None) -> str:
    kind = f"{order.amount} ⭐ Stars" if order.item_type == "stars" else f"Premium ({order.amount} дн.)"
    phone_part = format_phone(user_phone) if user_phone else "без номера"
    status_emoji = {
        "pending": "⏳",
        "paid": "💳",
        "fulfilled": "✅",
        "rejected": "❌",
    }.get(order.status, "•")
    return (
        f"{status_emoji} <b>#{order.id}</b> — {kind} ({order.price_xtr} XTR)\n"
        f"   TG: <code>{order.tg_id}</code> | Номер: <code>{phone_part}</code> | "
        f"Метод: {order.payment_method} | Статус: {order.status}"
    )


def orders_history_text(orders: Iterable[OrderRecord]) -> str:
    items = list(orders)
    if not items:
        return "🧾 <b>Мои заказы</b>\n\nПока заказов нет."
    lines = ["🧾 <b>Последние заказы</b>", ""]
    for o in items:
        kind = f"{o.amount} ⭐" if o.item_type == "stars" else f"Premium {o.amount} дн."
        emoji = {"pending": "⏳", "paid": "💳", "fulfilled": "✅", "rejected": "❌"}.get(o.status, "•")
        lines.append(f"{emoji} <b>#{o.id}</b> • {kind} • {o.price_xtr} XTR • {o.status}")
    return "\n".join(lines)


def stats_text(stats: StatsRecord) -> str:
    return (
        "📊 <b>Админ-панель KuniGram</b>\n\n"
        f"Пользователей: <b>{stats.total_users}</b>\n"
        f"Выдано номеров +69: <b>{stats.issued_numbers}</b>\n"
        f"Активных Premium: <b>{stats.premium_users}</b>\n"
        f"Продано Stars: <b>{stats.total_stars_sold} ⭐</b>\n"
        f"Выручка (XTR): <b>{stats.total_revenue_xtr}</b>\n"
        f"Ожидают подтверждения: <b>{stats.pending_orders}</b>\n\n"
        "<b>Команды:</b>\n"
        "• <code>/orders</code> — заявки на ручную выдачу\n"
        "• <code>/lookup &lt;+69XXXXX|tg_id&gt;</code> — карточка пользователя\n"
        "• <code>/grant_stars &lt;+69XXXXX|tg_id&gt; &lt;число&gt;</code>\n"
        "• <code>/grant_premium &lt;+69XXXXX|tg_id&gt; &lt;дни&gt;</code>\n"
        "• <code>/revoke_premium &lt;+69XXXXX|tg_id&gt;</code>"
    )


def otp_message_text(phone: str, code: str, expires_in: int) -> str:
    minutes = max(1, round(expires_in / 60))
    return (
        "🔐 <b>Код входа в KuniGram</b>\n\n"
        f"Номер: <code>{format_phone(phone)}</code>\n"
        f"Код: <code>{escape(code)}</code>\n\n"
        f"<i>Действует ~{minutes} мин. Никому не передавай этот код.</i>"
    )
