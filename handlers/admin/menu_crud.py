import logging
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import Category, Dish, OrderItem
from database.repository import (
    add_category, add_dish, delete_dish, get_categories, get_dishes, get_dish,
)
from keyboards.inline import (
    admin_categories_kb, admin_dishes_kb, admin_dish_edit_kb,
    admin_confirm_delete_kb, admin_main_kb,
)
from states.order import AddCategoryState, AddDishState, EditDishState

logger = logging.getLogger(__name__)
router = Router(name="admin_menu_crud")

# === ДОБАВЛЕНИЕ КАТЕГОРИИ С EMOJI ===

@router.callback_query(F.data == "adm:addcat")
async def cb_add_category_start(callback: CallbackQuery, state: FSMContext):
    """Начало добавления категории — спрашиваем emoji."""
    await state.set_state(AddCategoryState.waiting_for_emoji)
    await callback.message.answer(
        "➕ <b>Добавление новой категории</b>\n\n"
        "📱 Отправь смайлик для категории (например: 🍕, 🥤, 🍰):\n"
        "Или напиши <b>пропустить</b>, чтобы использовать стандартный 📂",
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(AddCategoryState.waiting_for_emoji, F.text & ~F.text.startswith("/"))
async def add_category_emoji(message: Message, state: FSMContext):
    """Получаем emoji для категории."""
    emoji = message.text.strip()
    
    if emoji.lower() == "пропустить":
        emoji = "📂"
    # Простая проверка: emoji обычно короткий (1-5 символов)
    elif len(emoji) > 5:
        await message.answer(
            "❌ Это не похоже на смайлик. Попробуй ещё раз или напиши <b>пропустить</b>.",
            parse_mode="HTML"
        )
        return
    
    await state.update_data(emoji=emoji)
    await state.set_state(AddCategoryState.waiting_for_name)
    await message.answer(f"✅ Принято: {emoji}\n\nТеперь введи название категории:")

@router.message(AddCategoryState.waiting_for_name, F.text & ~F.text.startswith("/"))
async def add_category_name(message: Message, state: FSMContext, session: AsyncSession):
    """Получаем название категории и создаём её."""
    name = message.text.strip()
    if not name:
        await message.answer("❌ Название категории не может быть пустым.")
        return
    
    data = await state.get_data()
    emoji = data.get("emoji", "📂")
    
    # Создаём категорию с emoji
    cat = Category(name=name, emoji=emoji)
    session.add(cat)
    await session.commit()
    
    await state.set_state(None)
    categories = await get_categories(session)
    await message.answer(
        f"✅ Категория {emoji} <b>{name}</b> добавлена.",
        reply_markup=admin_categories_kb(categories),
        parse_mode="HTML"
    )

# === ДОБАВЛЕНИЕ БЛЮДА ===

@router.callback_query(F.data.startswith("adddish:start:"))
async def cb_add_dish_start(callback: CallbackQuery, state: FSMContext):
    """Начало добавления блюда — спрашиваем название."""
    category_id = int(callback.data.split(":")[-1])
    await state.update_data(category_id=category_id)
    await state.set_state(AddDishState.waiting_for_name)
    await callback.message.answer("➕ Введи название блюда:")
    await callback.answer()

@router.message(AddDishState.waiting_for_name, F.text & ~F.text.startswith("/"))
async def add_dish_name(message: Message, state: FSMContext):
    """Получаем название блюда."""
    name = message.text.strip()
    if not name:
        await message.answer("❌ Название блюда не может быть пустым.")
        return
    await state.update_data(name=name)
    await state.set_state(AddDishState.waiting_for_description)
    await message.answer("📝 Теперь введи описание блюда:")

@router.message(AddDishState.waiting_for_description, F.text & ~F.text.startswith("/"))
async def add_dish_description(message: Message, state: FSMContext):
    """Получаем описание блюда."""
    description = message.text.strip()
    if not description:
        await message.answer("❌ Описание не может быть пустым.")
        return
    await state.update_data(description=description)
    await state.set_state(AddDishState.waiting_for_price)
    await message.answer("💰 Введи цену блюда (например: 299.99):")

@router.message(AddDishState.waiting_for_price, F.text & ~F.text.startswith("/"))
async def add_dish_price(message: Message, state: FSMContext):
    """Получаем цену блюда."""
    text = message.text.strip().replace(",", ".")
    try:
        price = float(text)
    except ValueError:
        await message.answer("❌ Цена должна быть числом. Например: 299.99")
        return
    if price <= 0:
        await message.answer("❌ Цена должна быть больше нуля.")
        return
    await state.update_data(price=price)
    await state.set_state(AddDishState.waiting_for_photo)
    await message.answer(
        "📷 Пришли фото, отправь ссылку на изображение или напиши <b>пропустить</b>.",
        parse_mode="HTML"
    )

@router.message(AddDishState.waiting_for_photo, F.photo)
async def add_dish_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Получаем фото блюда (file_id)."""
    photo_file_id = message.photo[-1].file_id
    data = await state.get_data()
    category_id = int(data["category_id"])
    
    await state.update_data(photo_file_id=photo_file_id, photo_url=None)
    await state.set_state(None)
    
    dish = await add_dish(
        session=session,
        name=data["name"],
        description=data["description"],
        price=float(data["price"]),
        category_id=category_id,
        photo_file_id=photo_file_id,
        photo_url=None,
    )
    
    dishes = await get_dishes(session, category_id, only_active=False)
    await message.answer(
        f"✅ Блюдо <b>{dish.name}</b> добавлено с фото.",
        reply_markup=admin_dishes_kb(category_id, dishes),
        parse_mode="HTML",
    )

@router.message(AddDishState.waiting_for_photo, F.text & ~F.text.startswith("/"))
async def add_dish_photo_text(message: Message, state: FSMContext, session: AsyncSession):
    """Получаем URL фото или пропускаем."""
    text = message.text.strip()
    data = await state.get_data()
    category_id = int(data["category_id"])
    
    if text.lower() == "пропустить":
        photo_file_id = None
        photo_url = None
    elif text.startswith(("http://", "https://")):
        photo_file_id = None
        photo_url = text
    else:
        await message.answer(
            "❌ Пришли фото, отправь URL изображения или напиши <b>пропустить</b>.",
            parse_mode="HTML"
        )
        return
    
    await state.update_data(photo_file_id=photo_file_id, photo_url=photo_url)
    await state.set_state(None)
    
    dish = await add_dish(
        session=session,
        name=data["name"],
        description=data["description"],
        price=float(data["price"]),
        category_id=category_id,
        photo_file_id=photo_file_id,
        photo_url=photo_url,
    )
    
    dishes = await get_dishes(session, category_id, only_active=False)
    
    msg = f"✅ Блюдо <b>{dish.name}</b> добавлено."
    if photo_url:
        msg += " (с фото по ссылке)"
    
    await message.answer(
        msg,
        reply_markup=admin_dishes_kb(category_id, dishes),
        parse_mode="HTML",
    )

# === РЕДАКТИРОВАНИЕ БЛЮДА ===

@router.callback_query(F.data.startswith("admedit:"))
async def cb_edit_dish_field(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Начало редактирования поля блюда."""
    parts = callback.data.split(":")
    field = parts[1]
    dish_id = int(parts[-1])
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await callback.answer("Блюдо не найдено", show_alert=True)
        return
    
    field_text = {
        "name": "название",
        "desc": "описание",
        "price": "цену",
        "photo": "фото",
    }.get(field, field)
    
    await state.update_data(dish_id=dish_id, field=field)
    await state.set_state(EditDishState.waiting_for_value)
    await callback.message.answer(f"✏️ Введи новое значение для {field_text}:")
    await callback.answer()

@router.message(EditDishState.waiting_for_value, F.text & ~F.text.startswith("/"))
async def edit_dish_text(message: Message, state: FSMContext, session: AsyncSession):
    """Редактирование текстовых полей или цены."""
    data = await state.get_data()
    dish_id = int(data["dish_id"])
    field = data["field"]
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await message.answer("❌ Блюдо не найдено.")
        await state.set_state(None)
        return
    
    if field in {"name", "desc"}:
        value = message.text.strip()
        if not value:
            await message.answer("❌ Значение не может быть пустым.")
            return
        if field == "name":
            dish.name = value
        else:
            dish.description = value
    elif field == "price":
        text = message.text.strip().replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            await message.answer("❌ Цена должна быть числом. Например: 299.99")
            return
        if value <= 0:
            await message.answer("❌ Цена должна быть больше нуля.")
            return
        dish.price = value
    else:
        await message.answer("❌ Для фото используйте фото или URL, а не текст.")
        return
    
    await session.commit()
    await state.set_state(None)
    await message.answer(
        "✅ Изменения сохранены.",
        reply_markup=admin_dish_edit_kb(dish.id, dish.category_id, dish.is_active),
    )

@router.message(EditDishState.waiting_for_value, F.photo)
async def edit_dish_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Редактирование фото блюда."""
    data = await state.get_data()
    dish_id = int(data["dish_id"])
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await message.answer("❌ Блюдо не найдено.")
        await state.set_state(None)
        return
    
    dish.photo_file_id = message.photo[-1].file_id
    dish.photo_url = None
    await session.commit()
    
    await state.set_state(None)
    await message.answer(
        "✅ Фото обновлено.",
        reply_markup=admin_dish_edit_kb(dish.id, dish.category_id, dish.is_active),
    )

# === АРХИВАЦИЯ/ВОЗВРАТ БЛЮДА ===

@router.callback_query(F.data.startswith("admdish:toggle:"))
async def cb_toggle_dish(callback: CallbackQuery, session: AsyncSession):
    """Переключение активности блюда (архивация/возврат)."""
    dish_id = int(callback.data.split(":")[-1])
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await callback.answer("Блюдо не найдено", show_alert=True)
        return
    
    dish.is_active = not dish.is_active
    await session.commit()
    
    category_id = dish.category_id
    dishes = await get_dishes(session, category_id, only_active=False)
    
    action = "архивировано" if not dish.is_active else "возвращено в меню"
    await callback.message.edit_text(
        f"🍽 <b>Блюда категории:</b>\n\n✅ Блюдо {action}.",
        reply_markup=admin_dishes_kb(category_id, dishes),
        parse_mode="HTML",
    )
    await callback.answer()

# === УДАЛЕНИЕ БЛЮДА ===

@router.callback_query(F.data.startswith("admdish:delete:"))
async def cb_delete_dish(callback: CallbackQuery, session: AsyncSession):
    """Запрос подтверждения удаления блюда."""
    dish_id = int(callback.data.split(":")[-1])
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await callback.answer("Блюдо не найдено", show_alert=True)
        return
    
    category_id = dish.category_id
    await callback.message.edit_text(
        f"⚠️ Ты уверен, что хочешь удалить блюдо <b>{dish.name}</b>?",
        reply_markup=admin_confirm_delete_kb(
            callback_ok=f"admdish:confirm_delete:{dish_id}",
            callback_back=f"adm:cat:{category_id}",
        ),
        parse_mode="HTML",
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admdish:confirm_delete:"))
async def cb_confirm_delete_dish(callback: CallbackQuery, session: AsyncSession):
    """Подтверждение удаления блюда с проверкой истории заказов."""
    dish_id = int(callback.data.split(":")[-1])
    
    dish = await session.get(Dish, dish_id)
    if not dish:
        await callback.answer("Блюдо не найдено", show_alert=True)
        return
    
    # Проверяем, есть ли у блюда связанные заказы
    has_history = await session.execute(
        select(OrderItem).where(OrderItem.dish_id == dish_id).limit(1)
    )
    
    if has_history.scalar_one_or_none() is not None:
        # Если есть история — только архивируем
        dish.is_active = False
        await session.commit()
        msg = "⚠️ Блюдо архивировано, чтобы не ломать историю заказов."
    else:
        # Если истории нет — удаляем полностью
        await delete_dish(session, dish_id)
        msg = "✅ Блюдо удалено."
    
    category_id = dish.category_id
    dishes = await get_dishes(session, category_id, only_active=False)
    
    await callback.message.edit_text(
        f"🍽 <b>Блюда категории:</b>\n\n{msg}",
        reply_markup=admin_dishes_kb(category_id, dishes),
        parse_mode="HTML",
    )
    await callback.answer(msg)

# === ОТМЕНА ДЕЙСТВИЙ АДМИНА ===

@router.message(F.text == "❌ Отмена")
async def cancel_admin_action(message: Message, state: FSMContext):
    """Отмена любого действия админа и возврат в главное меню."""
    await state.set_state(None)
    await message.answer(
        "❌ Действие отменено.",
        reply_markup=admin_main_kb()
    )