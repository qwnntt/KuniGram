"""Inline keyboards for KuniGram Bot."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .config import Settings


def main_menu_kb(has_phone: bool) -> InlineKeyboardMarkup:
    number_btn = InlineKeyboardButton(
        text="📱 Мой номер +69" if has_phone else "🎁 Получить бесплатный номер +69",
        callback_data="menu:number",
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [number_btn],
            [
                InlineKeyboardButton(text="⭐ Купить Stars", callback_data="menu:stars"),
                InlineKeyboardButton(text="👑 Купить Premium", callback_data="menu:premium"),
            ],
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile"),
                InlineKeyboardButton(text="🧾 Мои заказы", callback_data="menu:orders"),
            ],
            [InlineKeyboardButton(text="ℹ️ Помощь", callback_data="menu:help")],
        ]
    )


def back_to_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ В меню", callback_data="menu:home")]
        ]
    )


def stars_shop_kb(settings: Settings) -> InlineKeyboardMarkup:
    rows = []
    for pack in settings.stars_packs.values():
        badge = f" [{pack.badge}]" if pack.badge else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⭐ {pack.stars} Stars — {pack.price_xtr} XTR{badge}",
                    callback_data=f"item:stars:{pack.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="◀️ В меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def premium_shop_kb(settings: Settings) -> InlineKeyboardMarkup:
    rows = []
    for plan in settings.premium_plans.values():
        badge = f" [{plan.badge}]" if plan.badge else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"👑 {plan.title} — {plan.price_xtr} XTR{badge}",
                    callback_data=f"item:premium:{plan.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="◀️ В меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def checkout_choice_kb(item_type: str, item_id: str, price_xtr: int) -> InlineKeyboardMarkup:
    back = "menu:stars" if item_type == "stars" else "menu:premium"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"💫 Оплатить {price_xtr} Telegram Stars (мгновенно)",
                    callback_data=f"pay:xtr:{item_type}:{item_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📝 Оформить заявку админу вручную",
                    callback_data=f"pay:manual:{item_type}:{item_id}",
                )
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data=back)],
        ]
    )


def invoice_pay_kb(price_xtr: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"Оплатить {price_xtr} ⭐", pay=True)],
        ]
    )


def admin_order_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Подтвердить и выдать",
                    callback_data=f"adm:approve:{order_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Отклонить",
                    callback_data=f"adm:reject:{order_id}",
                ),
            ]
        ]
    )


def admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🧾 Заявки", callback_data="adm:orders"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:stats"),
            ]
        ]
    )
