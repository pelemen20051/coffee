"""
Бот для покупателей кофейни. Меню (с комментарием для баристы), корзина, оплата,
статус заказа, О нас (карта), отзывы.
"""
import asyncio
import html
import time
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest

import config
import database as db

bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))

def _get_barista_bot():
    from barista_bot import bot as barista_bot
    return barista_bot

dp = Dispatcher(storage=MemoryStorage())


class AddCommentStates(StatesGroup):
    comment = State()


class ReviewStates(StatesGroup):
    text = State()


async def safe_edit_text(message: types.Message, text: str, reply_markup=None):
    """edit_text без ошибки 'message is not modified'."""
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


def main_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="☕ Меню", callback_data="menu")
    kb.button(text="🛒 Корзина", callback_data="cart")
    kb.button(text="📦 Статус заказа", callback_data="order_status")
    kb.button(text="ℹ О нас", callback_data="about")
    kb.button(text="⭐ Отзывы", callback_data="reviews")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def back_to_main():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅ В главное меню", callback_data="main")
    return kb.as_markup()


@dp.message(Command("start"))
async def start(msg: types.Message):
    await db.add_buyer_user(msg.from_user.id)
    import time
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()
    if on_break:
        from datetime import datetime
        until_str = datetime.fromtimestamp(break_until).strftime("%H:%M")
        text = f"Добро пожаловать в кофейню ☕\n\n⏸ <b>Бариста на перерыве до {until_str}</b>. После окончания перерыва вам придёт уведомление."
    else:
        text = "Добро пожаловать в кофейню ☕"
    await msg.answer(text, reply_markup=main_menu())


def _break_banner(break_until, now_ts):
    if break_until is None or break_until <= now_ts:
        return ""
    from datetime import datetime
    until_str = datetime.fromtimestamp(break_until).strftime("%H:%M")
    return f"\n\n⏸ Бариста на перерыве до {until_str}.\n"


@dp.callback_query()
async def callbacks(call: types.CallbackQuery, state: FSMContext):
    await call.answer()
    menu = await db.get_menu()
    break_until, _ = await db.get_barista_break()
    now_ts = time.time()
    banner = _break_banner(break_until, now_ts)

    if call.data == "main":
        await state.clear()
        text = "Главное меню" + banner if banner else "Главное меню"
        await safe_edit_text(call.message, text, main_menu())
        return

    if call.data == "menu":
        kb = InlineKeyboardBuilder()
        for cat in menu:
            kb.button(text=cat, callback_data=f"cat:{cat}")
        kb.button(text="⬅ В главное меню", callback_data="main")
        kb.adjust(1)
        text = "Выберите категорию:" + banner if banner else "Выберите категорию:"
        await safe_edit_text(call.message, text, kb.as_markup())
        return

    if call.data.startswith("cat:"):
        cat = call.data.split(":", 1)[1]
        kb = InlineKeyboardBuilder()
        for item in menu.get(cat, []):
            text = f"{item['name']} {item['volume']} — {item['price']}"
            cb = f"add:{item['name']}|{item['volume']}|{item['price_int']}"
            kb.button(text=text, callback_data=cb)
        kb.button(text="⬅ Назад", callback_data="menu")
        kb.adjust(1)
        await safe_edit_text(call.message, html.escape(cat), kb.as_markup())
        return

    if call.data.startswith("add:"):
        _, data = call.data.split(":", 1)
        parts = data.split("|")
        if len(parts) != 3:
            await call.answer("Ошибка")
            return
        name, volume, price = parts[0], parts[1], int(parts[2])
        item = f"{name} {volume}"
        await state.set_state(AddCommentStates.comment)
        await state.update_data(pending_item=item, pending_price=price)
        await call.message.edit_text(
            f"✏️ Комментарий для баристы\n\n"
            f"Напиток: {html.escape(item)}\n\n"
            f"Добавки, сиропы, пожелания? Напишите текст или нажмите «Без комментария».",
            reply_markup=InlineKeyboardBuilder().row(
                types.InlineKeyboardButton(text="Без комментария", callback_data=f"add_skip:{data}"),
            ).as_markup(),
        )
        return

    if call.data.startswith("add_skip:"):
        await state.clear()
        _, data = call.data.split(":", 1)
        parts = data.split("|")
        if len(parts) != 3:
            await call.answer("Ошибка")
            return
        name, volume, price = parts[0], parts[1], int(parts[2])
        item = f"{name} {volume}"
        await db.add_to_cart(call.from_user.id, item, price, "")
        await call.answer("Добавлено в корзину ✅")
        await safe_edit_text(call.message, "Добавлено в корзину ✅", main_menu())
        return

    if call.data == "cart":
        cart = await db.get_cart(call.from_user.id)
        if not cart:
            await safe_edit_text(call.message, "Корзина пуста", main_menu())
            return

        total = sum(p for _, p, _ in cart)
        lines = []
        for item, price, comment in cart:
            line = f"{html.escape(item)} — {price}₽"
            if comment:
                line += f"\n  <i>коммент: {html.escape(comment)}</i>"
            lines.append(line)
        items = "\n".join(lines)

        kb = InlineKeyboardBuilder()
        kb.button(text="💳 Оплатить", callback_data="pay")
        kb.button(text="🗑 Очистить корзину", callback_data="cart_clear")
        kb.button(text="⬅ В главное меню", callback_data="main")
        kb.adjust(1)

        await safe_edit_text(
            call.message,
            f"🛒 <b>Корзина</b>\n\n{items}\n\n💰 Итого: {total}₽",
            kb.as_markup(),
        )
        return

    if call.data == "cart_clear":
        await db.clear_cart(call.from_user.id)
        await safe_edit_text(call.message, "🗑 Корзина очищена", main_menu())
        await call.answer("Корзина очищена")
        return

    if call.data == "order_status":
        order = await db.get_last_order(call.from_user.id)
        if not order:
            await safe_edit_text(call.message, "У вас нет заказов", main_menu())
            return

        oid, status = order
        await safe_edit_text(
            call.message,
            f"📦 <b>Заказ №{oid}</b>\nСтатус: <b>{html.escape(status)}</b>",
            main_menu(),
        )
        return

    if call.data == "about":
        kb = InlineKeyboardBuilder()
        kb.add(types.InlineKeyboardButton(text="📍 Открыть карту", url=config.MAP_URL))
        kb.add(types.InlineKeyboardButton(text="⬅ В главное меню", callback_data="main"))
        kb.adjust(1)
        await safe_edit_text(
            call.message,
            "ℹ <b>О нас</b>\n\nНаша кофейня ждёт вас! Нажмите кнопку ниже, чтобы открыть карту с местоположением.",
            kb.as_markup(),
        )
        return

    if call.data == "reviews":
        reviews = await db.get_reviews(15)
        from datetime import datetime
        if not reviews:
            text = "⭐ <b>Отзывы</b>\n\nПока нет отзывов. Станьте первым!"
        else:
            lines = ["⭐ <b>Отзывы</b>\n"]
            for rid, uid, username, rev_text, created_at in reviews:
                when = datetime.fromtimestamp(created_at).strftime("%d.%m.%Y %H:%M") if created_at else ""
                who = html.escape(username or f"ID{uid}")
                lines.append(f"• <b>{who}</b> ({when}):\n{html.escape(rev_text)}\n")
            text = "\n".join(lines)
        kb = InlineKeyboardBuilder()
        kb.add(types.InlineKeyboardButton(text="✏️ Написать отзыв", callback_data="review_write"))
        kb.add(types.InlineKeyboardButton(text="⬅ В главное меню", callback_data="main"))
        kb.adjust(1)
        await safe_edit_text(call.message, text, kb.as_markup())
        return

    if call.data == "review_write":
        await state.set_state(ReviewStates.text)
        await call.message.edit_text(
            "✏️ Напишите ваш отзыв (текстом):",
            reply_markup=InlineKeyboardBuilder().add(
                types.InlineKeyboardButton(text="Отмена", callback_data="main")
            ).as_markup(),
        )
        return

    if call.data == "pay":
        cart = await db.get_cart(call.from_user.id)
        total = sum(p for _, p, _ in cart)

        await bot.send_invoice(
            chat_id=call.from_user.id,
            title="Оплата заказа",
            description="Кофейня",
            payload="coffee_order",
            provider_token=config.PAYMENT_TOKEN,
            currency="RUB",
            prices=[types.LabeledPrice(label="Заказ", amount=total * 100)],
        )


@dp.pre_checkout_query()
async def pre_checkout(q: types.PreCheckoutQuery):
    await bot.answer_pre_checkout_query(q.id, ok=True)


@dp.message(AddCommentStates.comment, F.text)
async def add_comment_text(msg: types.Message, state: FSMContext):
    data = await state.get_data()
    item = data.get("pending_item")
    price = data.get("pending_price")
    await state.clear()
    if item is None or price is None:
        await msg.answer("Выберите напиток в меню.", reply_markup=main_menu())
        return
    comment = (msg.text or "").strip()[:500]
    await db.add_to_cart(msg.from_user.id, item, price, comment)
    await msg.answer("Добавлено в корзину ✅", reply_markup=main_menu())


@dp.message(ReviewStates.text, F.text)
async def review_text(msg: types.Message, state: FSMContext):
    text = (msg.text or "").strip()[:1000]
    await state.clear()
    if not text:
        await msg.answer("Отзыв не может быть пустым.", reply_markup=main_menu())
        return
    username = msg.from_user.username or msg.from_user.first_name or ""
    await db.add_review(msg.from_user.id, username, text)
    await msg.answer("Спасибо за отзыв! ✅", reply_markup=main_menu())


@dp.message(F.successful_payment)
async def success_payment(msg: types.Message):
    cart = await db.get_cart(msg.from_user.id)
    total = sum(p for _, p, _ in cart)
    lines = []
    for item, price, comment in cart:
        line = f"{item} — {price}₽"
        if comment:
            line += f" (коммент: {comment})"
        lines.append(line)
    items = "\n".join(lines)
    order_id = await db.create_order(msg.from_user.id, items, total)
    await db.clear_cart(msg.from_user.id)
    await msg.answer(
        f"🧾 <b>ЧЕК</b>\n"
        f"Заказ №{order_id}\n\n"
        f"{html.escape(items)}\n\n"
        f"💰 Итого: {total}₽\n\n"
        f"Спасибо за заказ!",
        reply_markup=back_to_main(),
    )
    try:
        barista_bot = _get_barista_bot()
        await barista_bot.send_message(
            config.BARISTA_ID,
            f"☕ <b>НОВЫЙ ЗАКАЗ №{order_id}</b>\n\n{html.escape(items)}\n\n💰 {total}₽",
        )
    except TelegramBadRequest as e:
        if "chat not found" not in str(e).lower():
            raise


async def main():
    await db.init_db()
    print("BUYER BOT STARTED")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
