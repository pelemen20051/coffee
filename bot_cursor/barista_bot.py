"""
Бот для баристы. Одна reply-кнопка «В главное меню»; заказы с inline-кнопками
статуса (принят, готов, выдан). Перерыв и стоп-лист — через inline.
"""
import html
import re
import time
from aiogram import Bot, Dispatcher, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command
from aiogram.types import KeyboardButton, InlineKeyboardButton
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from aiogram.fsm.storage.memory import MemoryStorage

import config
import database as db

bot = Bot(
    token=config.BARISTA_BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML"),
)
dp = Dispatcher(storage=MemoryStorage())


async def notify_client(user_id: int, order_id: int, status: str):
    try:
        await bot.send_message(
            user_id,
            f"Ваш заказ <b>№{order_id}</b>: <b>{html.escape(status)}</b>",
        )
    except Exception:
        pass


def reply_only_main():
    """Единственная reply-кнопка: В главное меню."""
    return ReplyKeyboardBuilder().add(
        KeyboardButton(text="⬅ В главное меню")
    ).as_markup(resize_keyboard=True)


def main_menu_inline(on_break: bool = False):
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="📋 Показать заказы", callback_data="bar_orders"))
    if on_break:
        kb.add(InlineKeyboardButton(text="✅ Выйти с перерыва", callback_data="bar_break_end"))
    else:
        kb.add(InlineKeyboardButton(text="☕ Уйти на перерыв", callback_data="bar_break_start"))
    kb.add(InlineKeyboardButton(text="🚫 Стоп-лист", callback_data="bar_stoplist"))
    kb.add(InlineKeyboardButton(text="🗑 Очистить выданные заказы", callback_data="bar_clear_delivered"))
    kb.adjust(1)
    return kb.as_markup()


def order_inline_kb(order_id: int):
    """Под заказом: Принят | Готов | Выдан."""
    return InlineKeyboardBuilder().row(
        InlineKeyboardButton(text="Принят", callback_data=f"ord_{order_id}_accept"),
        InlineKeyboardButton(text="Готов", callback_data=f"ord_{order_id}_ready"),
        InlineKeyboardButton(text="Выдан", callback_data=f"ord_{order_id}_delivered"),
    ).as_markup()


@dp.message(Command("start"))
async def start(message: types.Message):
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()
    await message.answer(
        "Привет, Бариста! 👨‍🍳\nВыберите команду:",
        reply_markup=reply_only_main(),
    )
    await message.answer(
        "Главное меню",
        reply_markup=main_menu_inline(on_break=on_break),
    )


@dp.message(F.text == "⬅ В главное меню")
async def back_to_main(message: types.Message):
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()
    await message.answer(
        "Главное меню 👨‍🍳",
        reply_markup=main_menu_inline(on_break=on_break),
    )


# ---------- Показать заказы (inline) ----------

@dp.callback_query(F.data == "bar_orders")
async def show_orders(call: types.CallbackQuery):
    await call.answer()
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()

    orders = await db.get_all_orders()
    if not orders:
        await call.message.edit_text(
            "Пока нет заказов 😔",
            reply_markup=InlineKeyboardBuilder().add(
                InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
            ).as_markup(),
        )
        return

    # Inline: под каждым заказом — свои кнопки не получится в одном сообщении.
    # Отправляем каждый заказ отдельным сообщением с кнопками под ним.
    await call.message.edit_text(
        "📋 <b>Заказы</b> (ниже — каждый заказ с кнопками статуса):",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
        ).as_markup(),
    )
    for order_id, user_id, items, total, status in orders:
        block = (
            f"<b>Заказ №{order_id}</b> | {total}₽ | {html.escape(status)}\n"
            f"Товары: {html.escape(items)}"
        )
        if status in ("принят", "готовится"):
            block += f"\n  → <b>Приготовить:</b> {html.escape(items)}"
        await call.message.answer(
            block,
            reply_markup=order_inline_kb(order_id),
        )


@dp.callback_query(F.data == "bar_main")
async def bar_main(call: types.CallbackQuery):
    await call.answer()
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()
    await call.message.edit_text(
        "Главное меню 👨‍🍳",
        reply_markup=main_menu_inline(on_break=on_break),
    )


@dp.callback_query(F.data == "bar_clear_delivered")
async def clear_delivered_orders(call: types.CallbackQuery):
    await call.answer()
    count = await db.clear_delivered_orders()
    break_until, _ = await db.get_barista_break()
    on_break = break_until is not None and break_until > time.time()
    text = f"🗑 Удалено выданных заказов: {count}" if count > 0 else "Нет выданных заказов для очистки."
    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
        ).as_markup(),
    )


# ---------- Статус заказа (inline) ----------

def _order_status_callback(callback_data: str):
    m = re.match(r"^ord_(\d+)_(accept|ready|delivered)$", callback_data)
    if not m:
        return None, None
    return int(m.group(1)), m.group(2)


@dp.callback_query(F.data.regexp(r"^ord_\d+_accept$"))
async def order_accept(call: types.CallbackQuery):
    order_id, _ = _order_status_callback(call.data)
    if not order_id:
        await call.answer()
        return
    break_until, _ = await db.get_barista_break()
    if break_until is not None and break_until > time.time():
        await call.answer("Сейчас перерыв. Выйдите с перерыва.", show_alert=True)
        return
    orders = await db.get_all_orders()
    order_map = {o[0]: o for o in orders}
    if order_id not in order_map:
        await call.answer("Заказ не найден", show_alert=True)
        return
    await db.update_order_status(order_id, "принят")
    _, user_id, items, total, _ = order_map[order_id]
    if user_id:
        await notify_client(user_id, order_id, "принят")
    await call.answer("Заказ принят ✅")
    # Обновить сообщение заказа
    block = (
        f"<b>Заказ №{order_id}</b> | {total}₽ | принят\n"
        f"Товары: {html.escape(items)}\n"
        f"  → <b>Приготовить:</b> {html.escape(items)}"
    )
    try:
        await call.message.edit_text(block, reply_markup=order_inline_kb(order_id))
    except Exception:
        pass


@dp.callback_query(F.data.regexp(r"^ord_\d+_ready$"))
async def order_ready(call: types.CallbackQuery):
    order_id, _ = _order_status_callback(call.data)
    if not order_id:
        await call.answer()
        return
    orders = await db.get_all_orders()
    order_map = {o[0]: o for o in orders}
    if order_id not in order_map:
        await call.answer("Заказ не найден", show_alert=True)
        return
    await db.update_order_status(order_id, "готов")
    _, user_id, items, total, _ = order_map[order_id]
    if user_id:
        await notify_client(user_id, order_id, "готов к выдаче")
    await call.answer("Готов к выдаче ✅")
    block = f"<b>Заказ №{order_id}</b> | {total}₽ | готов\nТовары: {html.escape(items)}"
    try:
        await call.message.edit_text(block, reply_markup=order_inline_kb(order_id))
    except Exception:
        pass


@dp.callback_query(F.data.regexp(r"^ord_\d+_delivered$"))
async def order_delivered(call: types.CallbackQuery):
    order_id, _ = _order_status_callback(call.data)
    if not order_id:
        await call.answer()
        return
    orders = await db.get_all_orders()
    order_map = {o[0]: o for o in orders}
    if order_id not in order_map:
        await call.answer("Заказ не найден", show_alert=True)
        return
    await db.update_order_status(order_id, "выдан")
    _, user_id, items, total, _ = order_map[order_id]
    if user_id:
        await notify_client(user_id, order_id, "выдан")
    await call.answer("Выдан ✅")
    block = f"<b>Заказ №{order_id}</b> | {total}₽ | выдан\nТовары: {html.escape(items)}"
    try:
        await call.message.edit_text(block, reply_markup=order_inline_kb(order_id))
    except Exception:
        pass


# ---------- Перерыв (inline) ----------

@dp.callback_query(F.data == "bar_break_start")
async def break_start(call: types.CallbackQuery):
    await call.answer()
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="15 мин", callback_data="break_15"))
    kb.add(InlineKeyboardButton(text="30 мин", callback_data="break_30"))
    kb.add(InlineKeyboardButton(text="60 мин", callback_data="break_60"))
    kb.add(InlineKeyboardButton(text="Отмена", callback_data="bar_main"))
    kb.adjust(3, 1)
    await call.message.edit_text(
        "Укажите длительность перерыва:",
        reply_markup=kb.as_markup(),
    )


@dp.callback_query(F.data.regexp(r"^break_(15|30|60)$"))
async def break_set(call: types.CallbackQuery):
    m = re.match(r"^break_(15|30|60)$", call.data)
    minutes = int(m.group(1))
    break_until = time.time() + minutes * 60
    await db.set_barista_break_until(break_until)
    from datetime import datetime
    until_str = datetime.fromtimestamp(break_until).strftime("%H:%M")
    await call.answer(f"Перерыв до {until_str} ✅")
    await call.message.edit_text(
        f"✅ Перерыв до <{until_str}> ({minutes} мин). Пользователи увидят это время.",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
        ).as_markup(),
    )


@dp.callback_query(F.data == "bar_break_end")
async def break_end(call: types.CallbackQuery):
    await call.answer()
    await db.clear_barista_break_and_set_notify()
    await call.message.edit_text(
        "✅ Вы вышли с перерыва. Пользователям будет отправлено уведомление.",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
        ).as_markup(),
    )


# ---------- Стоп-лист (inline) ----------

@dp.callback_query(F.data == "bar_stoplist")
async def stop_list_menu(call: types.CallbackQuery):
    await call.answer()
    pairs = await db.get_unique_drink_names()
    if not pairs:
        await call.message.edit_text(
            "Меню пусто — нечего добавлять в стоп-лист.",
            reply_markup=InlineKeyboardBuilder().add(
                InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main")
            ).as_markup(),
        )
        return

    lines = ["🚫 <b>Стоп-лист</b> (по названию — все размеры):\n"]
    kb = InlineKeyboardBuilder()
    for i, (category, name) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(category, name)
        status = "✅ в стопе" if on_stop else "доступен"
        lines.append(f"• <b>{html.escape(name)}</b> ({html.escape(category)}) — {status}")
        if on_stop:
            kb.add(InlineKeyboardButton(text=f"✅ Снять: {name}", callback_data=f"stop_off_{i}"))
        else:
            kb.add(InlineKeyboardButton(text=f"🚫 В стоп: {name}", callback_data=f"stop_on_{i}"))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "\n".join(lines) + "\n\nНажмите кнопку:",
        reply_markup=kb.as_markup(),
    )


@dp.callback_query(F.data.regexp(r"^stop_on_(\d+)$"))
async def stop_list_on(call: types.CallbackQuery):
    idx = int(re.match(r"^stop_on_(\d+)$", call.data).group(1))
    pairs = await db.get_unique_drink_names()
    if idx < 0 or idx >= len(pairs):
        await call.answer("Ошибка", show_alert=True)
        return
    category, name = pairs[idx]
    await db.set_stop_list_by_name(category, name, True)
    await call.answer("Добавлено в стоп-лист ✅")
    lines = ["🚫 <b>Стоп-лист</b> (по названию — все размеры):\n"]
    kb = InlineKeyboardBuilder()
    for i, (cat, n) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(cat, n)
        lines.append(f"• <b>{html.escape(n)}</b> ({html.escape(cat)}) — {'✅ в стопе' if on_stop else 'доступен'}")
        if on_stop:
            kb.add(InlineKeyboardButton(text=f"✅ Снять: {n}", callback_data=f"stop_off_{i}"))
        else:
            kb.add(InlineKeyboardButton(text=f"🚫 В стоп: {n}", callback_data=f"stop_on_{i}"))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "\n".join(lines) + "\n\nНажмите кнопку:",
        reply_markup=kb.as_markup(),
    )


@dp.callback_query(F.data.regexp(r"^stop_off_(\d+)$"))
async def stop_list_off(call: types.CallbackQuery):
    idx = int(re.match(r"^stop_off_(\d+)$", call.data).group(1))
    pairs = await db.get_unique_drink_names()
    if idx < 0 or idx >= len(pairs):
        await call.answer("Ошибка", show_alert=True)
        return
    category, name = pairs[idx]
    await db.set_stop_list_by_name(category, name, False)
    await call.answer("Снято со стоп-листа ✅")
    lines = ["🚫 <b>Стоп-лист</b> (по названию — все размеры):\n"]
    kb = InlineKeyboardBuilder()
    for i, (cat, n) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(cat, n)
        lines.append(f"• <b>{html.escape(n)}</b> ({html.escape(cat)}) — {'✅ в стопе' if on_stop else 'доступен'}")
        if on_stop:
            kb.add(InlineKeyboardButton(text=f"✅ Снять: {n}", callback_data=f"stop_off_{i}"))
        else:
            kb.add(InlineKeyboardButton(text=f"🚫 В стоп: {n}", callback_data=f"stop_on_{i}"))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="bar_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "\n".join(lines) + "\n\nНажмите кнопку:",
        reply_markup=kb.as_markup(),
    )
