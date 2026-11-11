import logging
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User, Order, OrderItem, Dish, Category, STATUS_ICONS, STATUS_LABELS
from database.repository import get_categories, get_dishes
from keyboards.inline import (
    orders_list_kb, admin_main_kb, admin_categories_kb, 
    admin_dishes_kb, order_admin_kb
)

logger = logging.getLogger(__name__)
router = Router(name="admin_panel")


# === Кнопка "📋 Активные заказы" ===
@router.callback_query(F.data == "adm:orders")
async def cb_admin_orders(callback: CallbackQuery, session: AsyncSession, user: User):
    # Получаем все заказы со статусом "new" или "working"
    result = await session.execute(
        select(Order)
        .where(Order.status.in_(["new", "working"]))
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
    
    if not categories:
        await callback.answer("Категории пока не добавлены", show_alert=True)
        return
    
    await callback.message.edit_text(
        "🍽 <b>Управление меню:</b>\n\nВыбери категорию:",
        reply_markup=admin_categories_kb(categories)
    )
    await callback.answer()


# === Клик по конкретному заказу (просмотр деталей) ===
@router.callback_query(F.data.startswith("adm:view:"))
async def cb_view_order(callback: CallbackQuery, session: AsyncSession, user: User):
    order_id = int(callback.data.split(":")[-1])
    
    result = await session.execute(
        select(Order).where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    
    # Получаем позиции заказа
    items_result = await session.execute(
        select(OrderItem).where(OrderItem.order_id == order_id)
    )
    items = items_result.scalars().all()
    
    # Формируем текст с деталями заказа
    items_lines = []
    for item in items:
        dish_result = await session.execute(
            select(Dish).where(Dish.id == item.dish_id)
        )
        dish = dish_result.scalar_one_or_none()
        if dish:
            items_lines.append(
                f"• {dish.name} — {item.quantity} шт. × {item.price_at_order:.2f} ₽ "
                f"= {item.quantity * item.price_at_order:.2f} ₽"
            )
    
    text = (
        f"📦 <b>Заказ №{order.id}</b>\n\n"
        f"👤 Клиент: {order.user.name} (тел.: {order.user.phone})\n"
        f"🆔 Telegram ID: <code>{order.user.telegram_id}</code>\n\n"
        f"📦 Состав:\n" + "\n".join(items_lines) + f"\n\n"
        f"💰 Сумма: <b>{order.total_sum:.2f} ₽</b>\n"
        f"📍 Адрес/стол: {order.address}\n"
        f"💳 Оплата: {order.payment_method}\n"
        f"📌 Статус: <b>{STATUS_LABELS.get(order.status, order.status)}</b>\n\n"
        f"Измени статус заказа:"
    )
    
    await callback.message.edit_text(text, reply_markup=order_admin_kb(order))
    await callback.answer()


# === Смена статуса заказа ===
@router.callback_query(F.data.startswith("adm:status:"))
async def cb_change_status(callback: CallbackQuery, session: AsyncSession, user: User):
    # adm:status:{order_id}:{new_status}
    parts = callback.data.split(":")
    order_id = int(parts[2])
    new_status = parts[3]
    
    result = await session.execute(
        select(Order).where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    
    order.status = new_status
    await session.commit()
    
    await callback.answer(f"✅ Статус изменён на: {STATUS_LABELS.get(new_status, new_status)}")
    
    # Возвращаемся к списку заказов
    await cb_admin_orders(callback, session, user)


# === Клик по категории в админке ===
@router.callback_query(F.data.startswith("adm:cat:"))
async def cb_admin_category(callback: CallbackQuery, session: AsyncSession, user: User):
    category_id = int(callback.data.split(":")[-1])
    
    dishes = await get_dishes(session, category_id, only_active=False)
    
    if not dishes:
        await callback.answer("В этой категории пока нет блюд", show_alert=True)
        return
    
    await callback.message.edit_text(
        f"🍽 <b>Блюда категории:</b>",
        reply_markup=admin_dishes_kb(category_id, dishes)
    )
    await callback.answer()


# === Кнопка "🏠 Админ-панель" (возврат в главное меню админа) ===
@router.callback_query(F.data == "adm:panel")
async def cb_admin_panel(callback: CallbackQuery, user: User):
    await callback.message.edit_text(
        f"👋 Привет, {user.name}!\n"
        f"Ты зарегистрирован как <b>администратор</b>. 🛠\n\n"
        f"Выбери раздел:",
        reply_markup=admin_main_kb()
    )
    await callback.answer()