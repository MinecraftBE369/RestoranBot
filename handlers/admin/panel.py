import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models import (
    User, Order, OrderItem, Dish, Category, STATUS_ICONS, STATUS_LABELS,
    STATUS_NEW, STATUS_IN_PROGRESS,
)
from database.repository import get_categories, get_dishes
from keyboards.inline import (
    orders_list_kb, admin_main_kb, admin_categories_kb,
    admin_dishes_kb, order_admin_kb, reply_to_client_kb,
)

logger = logging.getLogger(__name__)
router = Router(name="admin_panel")
REPLY_STATE = "admin:waiting_reply"


# === Кнопка "📋 Активные заказы" ===
@router.callback_query(F.data == "adm:orders")
async def cb_admin_orders(callback: CallbackQuery, session: AsyncSession, user: User):
    # Получаем все заказы со статусом "new" или "in_progress"
    result = await session.execute(
        select(Order)
        .where(Order.status.in_([STATUS_NEW, STATUS_IN_PROGRESS]))
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    
    if not orders:
        await callback.answer("Активных заказов нет 📭", show_alert=True)
        return
    
    # Формируем список заказов для клавиатуры
    await callback.message.edit_text(
        "📋 <b>Активные заказы:</b>",
        reply_markup=orders_list_kb(orders)
    )
    await callback.answer()


# === Кнопка "🍽 Управление меню" ===
@router.callback_query(F.data == "adm:menu")
async def cb_admin_menu(callback: CallbackQuery, session: AsyncSession, user: User):
    categories = await get_categories(session)
    
    # ИСПРАВЛЕНО: убрали return, чтобы кнопки добавления показывались всегда
    if not categories:
        text = "🍽 <b>Управление меню:</b>\nКатегорий пока нет. Добавь первую:"
    else:
        text = "🍽 <b>Управление меню:</b>\nВыбери категорию:"
        
    await callback.message.edit_text(
        text,
        reply_markup=admin_categories_kb(categories)
    )
    await callback.answer()


# === Клик по конкретному заказу (просмотр деталей) ===
@router.callback_query(F.data.startswith("adm:view:"))
async def cb_view_order(callback: CallbackQuery, session: AsyncSession, user: User):
    order_id = int(callback.data.split(":")[-1])
    
    # Подгружаем пользователя и позиции заказа одним запросом
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.user), selectinload(Order.items))
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    
    # Формируем текст с деталями заказа
    items_lines = []
    for item in order.items:
        dish = await session.get(Dish, item.dish_id)
        if dish:
            items_lines.append(
                f"• {dish.name} — {item.quantity} шт. × {item.price_at_order:.2f} ₽ "
                f"= {item.quantity * item.price_at_order:.2f} ₽"
            )
    
    composition = "\n".join(items_lines) if items_lines else "—"
    
    text = (
        f"📦 <b>Заказ №{order.id}</b>\n"
        f"👤 Клиент: {order.user.name} (тел.: {order.user.phone})\n"
        f"🆔 Telegram ID: <code>{order.user.telegram_id}</code>\n"
        f"📦 Состав:\n{composition}\n"
        f"💰 Сумма: <b>{order.total_sum:.2f} ₽</b>\n"
        f"📍 Адрес/стол: {order.address}\n"
        f"💳 Оплата: {order.payment_method}\n"
        f"📌 Статус: <b>{STATUS_LABELS.get(order.status, order.status)}</b>\n"
        f"Измени статус заказа:"
    )
    
    await callback.message.edit_text(text, reply_markup=order_admin_kb(order))
    await callback.answer()


# === Смена статуса заказа ===
@router.callback_query(F.data.startswith("adm:status:"))
async def cb_change_status(callback: CallbackQuery, session: AsyncSession, user: User, bot: Bot):
    # adm:status:{order_id}:{new_status}
    parts = callback.data.split(":")
    order_id = int(parts[2])
    new_status = parts[3]
    
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.user))
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    
    order.status = new_status
    await session.commit()
    
    # Уведомляем клиента о смене статуса
    try:
        await bot.send_message(
            chat_id=order.user.telegram_id,
            text=f"📦 Статус вашего заказа №{order.id} изменён: <b>{STATUS_LABELS.get(new_status, new_status)}</b>",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.warning("Не удалось уведомить клиента %s: %s", order.user.telegram_id, e)
    
    await callback.answer(f"✅ Статус изменён на: {STATUS_LABELS.get(new_status, new_status)}")
    
    # Возвращаемся к списку заказов
    await cb_admin_orders(callback, session, user)


# === Клик по категории в админке ===
@router.callback_query(F.data.startswith("adm:cat:"))
async def cb_admin_category(callback: CallbackQuery, session: AsyncSession, user: User):
    category_id = int(callback.data.split(":")[-1])
    dishes = await get_dishes(session, category_id, only_active=False)
    
    # УБРАЛИ return — показываем клавиатуру даже если блюд нет
    await callback.message.edit_text(
        "🍽 <b>Блюда категории:</b>",
        reply_markup=admin_dishes_kb(category_id, dishes)
    )
    await callback.answer()


# === Кнопка "🏠 Админ-панель" (возврат в главное меню админа) ===
@router.callback_query(F.data == "adm:panel")
async def cb_admin_panel(callback: CallbackQuery, user: User):
    await callback.message.edit_text(
        f"👋 Привет, {user.name}!\n"
        f"Ты зарегистрирован как <b>администратор</b>. 🛠\n"
        f"Выбери раздел:",
        reply_markup=admin_main_kb()
    )
    await callback.answer()


# === Кнопка "👤 Связаться с клиентом" ===
@router.callback_query(F.data.startswith("adm:contact:"))
async def cb_contact_client(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    order_id = int(callback.data.split(":")[-1])
    
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.user))
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    
    if not order or not order.user:
        await callback.answer("Клиент не найден", show_alert=True)
        return
    
    await state.update_data(reply_target=order.user.telegram_id)
    await state.set_state(REPLY_STATE)
    await callback.message.answer(
        f"✉️ Напиши ответ для клиента <code>{order.user.telegram_id}</code>.\n"
        f"Для отмены — /cancel",
        parse_mode="HTML"
    )
    await callback.answer()


# === Кнопка "✉️ Ответить клиенту" (из уведомления о помощи) ===
@router.callback_query(F.data.startswith("adm:reply:"))
async def cb_reply_to_client(callback: CallbackQuery, state: FSMContext):
    client_id = int(callback.data.split(":")[-1])
    await state.update_data(reply_target=client_id)
    await state.set_state(REPLY_STATE)
    await callback.message.answer(
        f"✉️ Напиши ответ для клиента <code>{client_id}</code>.\n"
        f"Для отмены — /cancel",
        parse_mode="HTML"
    )
    await callback.answer()


# === Отправка ответа клиенту ===
@router.message(F.state == REPLY_STATE, F.text & ~F.text.startswith("/"))
async def send_reply(message: Message, state: FSMContext, bot: Bot):
    from aiogram.exceptions import TelegramForbiddenError
    
    data = await state.get_data()
    target = data.get("reply_target")
    
    if not target:
        await message.answer("❌ Не удалось определить получателя.")
        await state.set_state(None)
        return
    
    try:
        await bot.send_message(
            chat_id=target,
            text=f"💬 Ответ от администратора ресторана:\n\n{message.text}",
        )
        await message.answer(f"✅ Ответ отправлен клиенту {target}.")
    except TelegramForbiddenError:
        await message.answer("❌ Клиент заблокировал бота — ответить не удалось.")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")
    
    await state.set_state(None)


# === Отмена действий админа ===
@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.set_state(None)
    await message.answer("❌ Отменено.", reply_markup=admin_main_kb())