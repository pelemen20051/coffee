"""
Бот для администратора. Управление меню по категориям: категории и напитки (добавление,
удаление, редактирование). Стоп-лист для позиций, которых нет в наличии.
Доступ только для пользователей из config.ADMIN_IDS.
"""
import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

import config
import database as db
import security

bot = Bot(token=config.ADMIN_BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


def is_admin(user_id: int) -> bool:
    if not config.ADMIN_IDS:
        return True
    return user_id in config.ADMIN_IDS


# --- FSM: добавление напитка (с выбором категории) ---
class AddItemStates(StatesGroup):
    category = State()
    name = State()
    volume = State()
    price = State()


# --- FSM: добавление категории (сразу ведёт к добавлению первого напитка) ---
class AddCategoryStates(StatesGroup):
    category_name = State()


# --- FSM: редактирование напитка ---
class EditItemStates(StatesGroup):
    choose_id = State()
    category = State()
    name = State()
    volume = State()
    price = State()


# --- FSM: переименование категории ---
class RenameCategoryStates(StatesGroup):
    new_name = State()


def main_menu_kb():
    kb = InlineKeyboardBuilder()
    kb.add(
        InlineKeyboardButton(text="📋 Показать меню", callback_data="admin_show_menu"),
        InlineKeyboardButton(text="📁 Категории", callback_data="admin_categories"),
    )
    kb.add(
        InlineKeyboardButton(text="☕️ Напитки по категории", callback_data="admin_drinks"),
        InlineKeyboardButton(text="🚫 Стоп-лист", callback_data="admin_stoplist"),
    )
    kb.adjust(2)
    return kb.as_markup()


def back_kb():
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="🔙 В главное меню", callback_data="admin_main"))
    return kb.as_markup()


@dp.message(Command("start"))
async def start(msg: types.Message):
    if not is_admin(msg.from_user.id):
        await msg.answer("❌У вас нет доступа к этому боту.")
        return
    await msg.answer(
        "👑 <Панель администратора>\n\n"
        "Управление меню кофейни: категории, напитки, стоп-лист.",
        reply_markup=main_menu_kb(),
    )


@dp.callback_query(F.data == "admin_main")
async def admin_main(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await call.message.edit_text(
        "👑 Главное меню админки",
        reply_markup=main_menu_kb(),
    )
    await call.answer()


# ---------- Показать меню ----------
@dp.callback_query(F.data == "admin_show_menu")
async def admin_show_menu(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return

    rows = await db.get_menu_with_ids()
    if not rows:
        await call.message.edit_text(
            "Меню пусто. Добавьте категории и напитки.",
            reply_markup=back_kb(),
        )
        await call.answer()
        return

    by_cat = {}
    for mid, cat, name, volume, price, on_stop in rows:
        by_cat.setdefault(cat, []).append((mid, name, volume, price, on_stop))

    text = "📋 <Текущее меню>\n\n"
    for cat in sorted(by_cat):
        text += f"<{cat}>\n"
        for mid, name, volume, price, on_stop in by_cat[cat]:
            stop = " 🚫" if on_stop else ""
            text += f"  {name} {volume} — {price}{stop}\n"
        text += "\n"

    await call.message.edit_text(text, reply_markup=back_kb())
    await call.answer()


# ---------- Категории ----------
@dp.callback_query(F.data == "admin_categories")
async def admin_categories(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return

    categories = await db.get_categories()
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="➕ Добавить категорию", callback_data="admin_cat_add"))
    if categories:
        kb.add(InlineKeyboardButton(text="🗑 Удалить категорию", callback_data="admin_cat_del_list"))
        kb.add(InlineKeyboardButton(text="✏️ Переименовать категорию", callback_data="admin_cat_rename_list"))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main"))
    kb.adjust(1)

    text = "📁 <Категории>\n\n"
    if categories:
        text += "Сейчас в меню: " + ", ".join(categories)
    else:
        text += "Пока нет категорий. Добавьте категорию (при добавлении первого напитка в новую категорию она создаётся)."

    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@dp.callback_query(F.data == "admin_cat_add")
async def admin_cat_add_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(AddCategoryStates.category_name)
    await call.message.edit_text(
        "Введите <название новой категории>. После этого вы добавите первый напиток в эту категорию.",
        reply_markup=back_kb(),
    )
    await call.answer()


@dp.message(AddCategoryStates.category_name, F.text)
async def admin_cat_add_name(msg: types.Message, state: FSMContext):
    ok, err = security.validate_category(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    cat = security.sanitize_text(msg.text, security.MAX_CATEGORY_LEN)
    await state.clear()
    await state.update_data(category=cat)
    await state.set_state(AddItemStates.name)
    await msg.answer(
        f"Категория «{cat}» будет создана при добавлении напитка.\nВведите <название> напитка:",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "admin_cat_del_list")
async def admin_cat_del_list(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    categories = await db.get_categories()
    if not categories:
        await call.answer("Нет категорий", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for c in categories:
        kb.add(InlineKeyboardButton(text=f"🗑 {c}", callback_data=f"catdel_{c}"))
    kb.add(InlineKeyboardButton(text="⬅ Назад", callback_data="admin_categories"))
    kb.adjust(1)
    await call.message.edit_text(
        "Выберите категорию для <удаления> (удалятся все напитки в ней):",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("catdel_"))
async def admin_cat_del_confirm(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("catdel_", "", 1)
    await db.delete_category(cat)
    await call.message.edit_text(
        f"✅ Категория «{cat}» и все напитки в ней удалены.",
        reply_markup=back_kb(),
    )
    await call.answer("Удалено")


@dp.callback_query(F.data == "admin_cat_rename_list")
async def admin_cat_rename_list(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    categories = await db.get_categories()
    if not categories:
        await call.answer("Нет категорий", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for c in categories:
        kb.add(InlineKeyboardButton(text=c, callback_data=f"catren_{c}"))
    kb.add(InlineKeyboardButton(text="⬅ Назад", callback_data="admin_categories"))
    kb.adjust(1)
    await call.message.edit_text(
        "Выберите категорию для <переименования>:",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("catren_"))
async def admin_cat_rename_ask(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("catren_", "", 1)
    await state.update_data(rename_old_cat=cat)
    await state.set_state(RenameCategoryStates.new_name)
    await call.message.edit_text(
        f"Введите <новое название> для категории «{cat}»:",
        reply_markup=back_kb(),
    )
    await call.answer()


@dp.message(RenameCategoryStates.new_name, F.text)
async def admin_cat_rename_do(msg: types.Message, state: FSMContext):
    ok, err = security.validate_category(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    new_name = security.sanitize_text(msg.text, security.MAX_CATEGORY_LEN)
    data = await state.get_data()
    await state.clear()
    old_name = data["rename_old_cat"]
    await db.rename_category(old_name, new_name)
    await msg.answer(
        f"✅ Категория «{old_name}» переименована в «{new_name}».",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main")
        ).as_markup(),
    )


# ---------- Напитки по категории ----------
@dp.callback_query(F.data == "admin_drinks")
async def admin_drinks(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    categories = await db.get_categories()
    if not categories:
        await call.message.edit_text(
            "Сначала добавьте категорию (раздел Категории → Добавить категорию).",
            reply_markup=back_kb(),
        )
        await call.answer()
        return
    kb = InlineKeyboardBuilder()
    for c in categories:
        kb.add(InlineKeyboardButton(text=c, callback_data=f"drinkcat_{c}"))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "Выберите <категорию> для управления напитками:",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("drinkcat_"))
async def admin_drinks_in_category(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("drinkcat_", "", 1)
    items = await db.get_menu_items_by_category(cat)
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="➕ Добавить напиток", callback_data=f"drinkadd_{cat}"))
    if items:
        kb.add(InlineKeyboardButton(text="🗑 Удалить напиток", callback_data=f"drinkdel_{cat}"))
        kb.add(InlineKeyboardButton(text="✏️ Редактировать напиток", callback_data=f"drinkedit_{cat}"))
    kb.add(InlineKeyboardButton(text="⬅ К выбору категории", callback_data="admin_drinks"))
    kb.adjust(1)

    text = f"🍷 <Категория: {cat}>\n\n"
    if items:
        for mid, name, volume, price, on_stop in items:
            stop = " 🚫" if on_stop else ""
            text += f"  {name} {volume} — {price}{stop}\n"
    else:
        text += "Пока нет напитков. Добавьте первый."

    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


# Добавить напиток: выбор категории или из контекста (drinkadd_Категория)
@dp.callback_query(F.data.startswith("drinkadd_"))
async def admin_drink_add_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("drinkadd_", "", 1)
    await state.update_data(category=cat)
    await state.set_state(AddItemStates.name)
    await call.message.edit_text(
        f"Добавление напитка в категорию «{cat}».\nВведите <название> напитка:",
        reply_markup=back_kb(),
    )
    await call.answer()


@dp.message(AddItemStates.name, F.text)
async def add_name(msg: types.Message, state: FSMContext):
    ok, err = security.validate_menu_name(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    await state.update_data(name=security.sanitize_text(msg.text, security.MAX_NAME_LEN))
    await state.set_state(AddItemStates.volume)
    await msg.answer("Введите <объём> (например: 250мл или 0,4):")


@dp.message(AddItemStates.volume, F.text)
async def add_volume(msg: types.Message, state: FSMContext):
    ok, err = security.validate_volume(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    await state.update_data(volume=security.sanitize_text(msg.text, security.MAX_VOLUME_LEN))
    await state.set_state(AddItemStates.price)
    await msg.answer("Введите <цену> (например: 200р или 200):")


@dp.message(AddItemStates.price, F.text)
async def add_price(msg: types.Message, state: FSMContext):
    ok, err = security.validate_price(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    price = security.sanitize_text(msg.text, security.MAX_PRICE_LEN)
    data = await state.get_data()
    await state.clear()
    category = data["category"]
    name = data["name"]
    volume = data["volume"]
    await db.add_menu_item(category, name, volume, price)
    await msg.answer(
        f"✅ Добавлено: {category} — {name} {volume} — {price}",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main")
        ).as_markup(),
    )


# Удалить напиток в категории
@dp.callback_query(F.data.startswith("drinkdel_"))
async def admin_drink_del_list(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("drinkdel_", "", 1)
    items = await db.get_menu_items_by_category(cat)
    if not items:
        await call.answer("В этой категории нет напитков", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for mid, name, volume, price, _ in items:
        kb.add(
            InlineKeyboardButton(
                text=f"🗑 {name} {volume} — {price}",
                callback_data=f"del_{mid}",
            )
        )
    kb.add(InlineKeyboardButton(text="⬅ Назад", callback_data=f"drinkcat_{cat}"))
    kb.adjust(1)
    await call.message.edit_text(
        f"Выберите напиток в «{cat}» для <удаления>:",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("del_"))
async def admin_delete_confirm(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    item_id = int(call.data.split("_")[1])
    await db.delete_menu_item(item_id)
    await call.message.edit_text(
        "✅ Позиция удалена.",
        reply_markup=back_kb(),
    )
    await call.answer("Удалено")


# Редактировать напиток в категории
@dp.callback_query(F.data.startswith("drinkedit_"))
async def admin_drink_edit_list(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    cat = call.data.replace("drinkedit_", "", 1)
    items = await db.get_menu_items_by_category(cat)
    if not items:
        await call.answer("В этой категории нет напитков", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for mid, name, volume, price, _ in items:
        kb.add(
            InlineKeyboardButton(
                text=f"✏️ {name} {volume} — {price}",
                callback_data=f"edit_{mid}",
            )
        )
    kb.add(InlineKeyboardButton(text="⬅ Назад", callback_data=f"drinkcat_{cat}"))
    kb.adjust(1)
    await call.message.edit_text(
        f"Выберите напиток в «{cat}» для <редактирования>:",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("edit_"))
async def admin_edit_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    item_id = int(call.data.split("_")[1])
    await state.update_data(edit_id=item_id)
    await state.set_state(EditItemStates.category)
    await call.message.edit_text(
        "Введите новую <категорию> (или оставьте текущую):",
        reply_markup=back_kb(),
    )
    await call.answer()


@dp.message(EditItemStates.category, F.text)
async def edit_category(msg: types.Message, state: FSMContext):
    ok, err = security.validate_category(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    await state.update_data(category=security.sanitize_text(msg.text, security.MAX_CATEGORY_LEN))
    await state.set_state(EditItemStates.name)
    await msg.answer("Введите новое <название>:")


@dp.message(EditItemStates.name, F.text)
async def edit_name(msg: types.Message, state: FSMContext):
    ok, err = security.validate_menu_name(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    await state.update_data(name=security.sanitize_text(msg.text, security.MAX_NAME_LEN))
    await state.set_state(EditItemStates.volume)
    await msg.answer("Введите новый <объём>:")


@dp.message(EditItemStates.volume, F.text)
async def edit_volume(msg: types.Message, state: FSMContext):
    ok, err = security.validate_volume(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    await state.update_data(volume=security.sanitize_text(msg.text, security.MAX_VOLUME_LEN))
    await state.set_state(EditItemStates.price)
    await msg.answer("Введите новую <цену>:")


@dp.message(EditItemStates.price, F.text)
async def edit_price(msg: types.Message, state: FSMContext):
    ok, err = security.validate_price(msg.text)
    if not ok:
        await msg.answer(f"❌ {err}")
        return
    price = security.sanitize_text(msg.text, security.MAX_PRICE_LEN)
    data = await state.get_data()
    await state.clear()
    item_id = data["edit_id"]
    category = data["category"]
    name = data["name"]
    volume = data["volume"]
    await db.update_menu_item(item_id, category, name, volume, price)
    await msg.answer(
        f"✅ Обновлено: {category} — {name} {volume} — {price}",
        reply_markup=InlineKeyboardBuilder().add(
            InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main")
        ).as_markup(),
    )


# ---------- Стоп-лист (по названию напитка — все размеры) ----------
@dp.callback_query(F.data == "admin_stoplist")
async def admin_stoplist(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    pairs = await db.get_unique_drink_names()
    if not pairs:
        await call.message.edit_text(
            "Меню пусто. Нечего добавлять в стоп-лист.",
            reply_markup=back_kb(),
        )
        await call.answer()
        return
    kb = InlineKeyboardBuilder()
    for i, (cat, name) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(cat, name)
        if on_stop:
            label = f"✅ Снять: {name} ({cat})"
            cb = f"stopname_off_{i}"
        else:
            label = f"🚫 В стоп: {name} ({cat})"
            cb = f"stopname_on_{i}"
        kb.add(InlineKeyboardButton(text=label, callback_data=cb))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main"))
    kb.adjust(1)
    text = (
        "🚫 <Стоп-лист> (по названию напитка — все размеры)\n\n"
        "Позиции в стоп-листе не показываются покупателям. "
        "При добавлении напитка в стоп — все его размеры скрываются."
    )
    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@dp.callback_query(F.data.regexp(r"^stopname_on_(\d+)$"))
async def admin_stop_name_on(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    import re
    m = re.match(r"^stopname_on_(\d+)$", call.data)
    idx = int(m.group(1))
    pairs = await db.get_unique_drink_names()
    if idx < 0 or idx >= len(pairs):
        await call.answer("Ошибка", show_alert=True)
        return
    category, name = pairs[idx]
    await db.set_stop_list_by_name(category, name, True)
    await call.answer("Все размеры добавлены в стоп-лист")
    # Обновляем экран
    kb = InlineKeyboardBuilder()
    for i, (cat, name) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(cat, name)
        if on_stop:
            label = f"✅ Снять: {name} ({cat})"
            cb = f"stopname_off_{i}"
        else:
            label = f"🚫 В стоп: {name} ({cat})"
            cb = f"stopname_on_{i}"
        kb.add(InlineKeyboardButton(text=label, callback_data=cb))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "🚫 <Стоп-лист>\n\nВсе размеры напитка добавлены в стоп. Покупатели их не увидят.",
        reply_markup=kb.as_markup(),
    )


@dp.callback_query(F.data.regexp(r"^stopname_off_(\d+)$"))
async def admin_stop_name_off(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    import re
    m = re.match(r"^stopname_off_(\d+)$", call.data)
    idx = int(m.group(1))
    pairs = await db.get_unique_drink_names()
    if idx < 0 or idx >= len(pairs):
        await call.answer("Ошибка", show_alert=True)
        return
    category, name = pairs[idx]
    await db.set_stop_list_by_name(category, name, False)
    await call.answer("Все размеры сняты со стоп-листа")
    kb = InlineKeyboardBuilder()
    for i, (cat, name) in enumerate(pairs):
        on_stop = await db.is_drink_name_on_stop_list(cat, name)
        if on_stop:
            label = f"✅ Снять: {name} ({cat})"
            cb = f"stopname_off_{i}"
        else:
            label = f"🚫 В стоп: {name} ({cat})"
            cb = f"stopname_on_{i}"
        kb.add(InlineKeyboardButton(text=label, callback_data=cb))
    kb.add(InlineKeyboardButton(text="⬅ В главное меню", callback_data="admin_main"))
    kb.adjust(1)
    await call.message.edit_text(
        "🚫 <Стоп-лист>\n\nВсе размеры напитка сняты со стоп-листа. Снова доступны покупателям.",
        reply_markup=kb.as_markup(),
    )


async def main():
    if not config.ADMIN_BOT_TOKEN:
        print("⚠️ ADMIN_BOT_TOKEN не задан в config.py. Заполните токен админ-бота.")
        return
    await db.init_db()
    print("ADMIN BOT STARTED")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
