"""User-facing handlers: /start (deep links), +69 XXXXX issuance, profile, shop."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..db import Database
from ..keyboards import (
    back_to_menu_kb,
    main_menu_kb,
    premium_shop_kb,
    stars_shop_kb,
)
from ..server_adapter import ServerAdapter
from ..texts import (
    help_text,
    number_issued_text,
    orders_history_text,
    premium_shop_text,
    profile_text,
    stars_shop_text,
    welcome_text,
)

router = Router(name="user")


async def _issue_or_show_number(
    target_user,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> tuple[str, bool]:
    user, created_now = await db.issue_free_number(
        tg_id=target_user.id,
        username=target_user.username,
        first_name=target_user.first_name,
    )
    if created_now and user.phone:
        await adapter.provision_number(user.tg_id, user.phone)
    return number_issued_text(user, created_now, settings), True


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    payload = (command.args or "").strip().lower()

    if payload == "register":
        text, _ = await _issue_or_show_number(message.from_user, db, adapter, settings)
        await message.answer(text, reply_markup=main_menu_kb(has_phone=True))
        return
    if payload == "stars":
        await message.answer(stars_shop_text(user), reply_markup=stars_shop_kb(settings))
        return
    if payload == "premium":
        await message.answer(premium_shop_text(user), reply_markup=back_to_menu_kb())
        return

    await message.answer(
        welcome_text(user, settings),
        reply_markup=main_menu_kb(has_phone=bool(user.phone)),
    )


@router.message(Command("number"))
async def cmd_number(
    message: Message,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    if message.from_user is None:
        return
    text, has_phone = await _issue_or_show_number(message.from_user, db, adapter, settings)
    await message.answer(text, reply_markup=main_menu_kb(has_phone=has_phone))


@router.message(Command("profile"))
async def cmd_profile(message: Message, db: Database, settings: Settings) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    await message.answer(profile_text(user, settings), reply_markup=main_menu_kb(has_phone=bool(user.phone)))


@router.message(Command("stars"))
async def cmd_stars(message: Message, db: Database, settings: Settings) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    await message.answer(stars_shop_text(user), reply_markup=stars_shop_kb(settings))


@router.message(Command("premium"))
async def cmd_premium(message: Message, db: Database, settings: Settings) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    await message.answer(premium_shop_text(user), reply_markup=back_to_menu_kb())


@router.callback_query(F.data == "menu:home")
async def cb_home(call: CallbackQuery, db: Database, settings: Settings) -> None:
    user = await db.upsert_user(
        tg_id=call.from_user.id,
        username=call.from_user.username,
        first_name=call.from_user.first_name,
    )
    if call.message:
        await call.message.edit_text(
            welcome_text(user, settings),
            reply_markup=main_menu_kb(has_phone=bool(user.phone)),
        )
    await call.answer()


@router.callback_query(F.data == "menu:number")
async def cb_number(
    call: CallbackQuery,
    db: Database,
    adapter: ServerAdapter,
    settings: Settings,
) -> None:
    text, has_phone = await _issue_or_show_number(call.from_user, db, adapter, settings)
    if call.message:
        await call.message.edit_text(text, reply_markup=main_menu_kb(has_phone=has_phone))
    await call.answer("Готово!")


@router.callback_query(F.data == "menu:stars")
async def cb_stars(call: CallbackQuery, db: Database, settings: Settings) -> None:
    user = await db.upsert_user(call.from_user.id, call.from_user.username, call.from_user.first_name)
    if call.message:
        await call.message.edit_text(stars_shop_text(user), reply_markup=stars_shop_kb(settings))
    await call.answer()


@router.callback_query(F.data == "menu:premium")
async def cb_premium(call: CallbackQuery, db: Database, settings: Settings) -> None:
    user = await db.upsert_user(call.from_user.id, call.from_user.username, call.from_user.first_name)
    if call.message:
        await call.message.edit_text(premium_shop_text(user), reply_markup=back_to_menu_kb())
    await call.answer()


@router.callback_query(F.data == "menu:profile")
async def cb_profile(call: CallbackQuery, db: Database, settings: Settings) -> None:
    user = await db.upsert_user(call.from_user.id, call.from_user.username, call.from_user.first_name)
    if call.message:
        await call.message.edit_text(profile_text(user, settings), reply_markup=back_to_menu_kb())
    await call.answer()


@router.callback_query(F.data == "menu:orders")
async def cb_orders(call: CallbackQuery, db: Database) -> None:
    orders = await db.list_user_orders(call.from_user.id, limit=10)
    if call.message:
        await call.message.edit_text(orders_history_text(orders), reply_markup=back_to_menu_kb())
    await call.answer()


@router.callback_query(F.data == "menu:help")
async def cb_help(call: CallbackQuery, settings: Settings) -> None:
    if call.message:
        await call.message.edit_text(help_text(settings), reply_markup=back_to_menu_kb())
    await call.answer()
