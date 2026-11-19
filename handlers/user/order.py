import logging
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import ADMINS_IDS
from database.models import User
from database.repository import create_order, get_dish
from states.order import OrderState
from keyboards.inline import payment_kb, confirm_order_kb, PAYMENT_LABELS, order_admin_kb
from keyboards.reply import cancel_kb, main_menu_kb
from handlers.user.cart import get_cart, save_cart, cart_sum

logger = logging.getLogger(__name__)
router = Router(name="order")

async def notify_admins(bot: Bot, order, user: User, items_lines: list[str]) -> int:
    """Отправляет каждому админу уведомление о новом заказе."""
    text = (
        f"🔔 <b>НОВЫЙ ЗАКАЗ №{order.id}</b>\n"
        f"👤 Клиент: {user.name} (тел.: {user.phone})\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"📦 Состав:\n" + "\n".join(items_lines) + "\n"
        f"💰 Сумма: <b>{order.total_sum:.2f} ₽</b>\n"
        f"📍 Адрес/стол: {order.address}\n"
        f"💳 Оплата: {order.payment_method}"
    )
    markup = order_admin_kb(order)
    delivered = 0
    for admin_id in ADMINS_IDS:
        try:
            await bot.send_message(chat_id=admin_id, text=text, reply_markup=markup)
            delivered += 1
            logger.info("Уведомление о заказе №%s доставлено админу %s", order.id, admin_id)
        except Exception as e:
            logger.warning("Не удалось уведомить админа %s: %s", admin_id, e)
    return delivered

@router.callback_query(F.data == "order:start")
async def cb_start_order(callback: CallbackQuery, state: FSMContext):
    cart = await get_cart(state)
    if not cart:
        await callback.answer("Корзина пуста!", show_alert=True)
        return
    
    # Сохраняем корзину в FSM, чтобы не потерять на следующих шагах
    await state.update_data(cart=cart)
    await state.set_state(OrderState.waiting_for_address)
    await callback.message.answer(
        "📦 Оформление заказа...\n"
        "Введи, пожалуйста, <b>адрес доставки</b> или <b>номер столика</b>:",
        reply_markup=cancel_kb(),
    )
    await callback.answer()

@router.message(F.text == "❌ Отмена")
async def cancel_order(message: Message, state: FSMContext):
    await state.set_state(None)
    await message.answer("❌ Оформление отменено. Заказ остался в корзине.", reply_markup=main_menu_kb())

@router.message(OrderState.waiting_for_address, F.text & ~F.text.startswith("/"))
async def get_address(message: Message, state: FSMContext):
    address = message.text.strip()
    if len(address) < 5:
        await message.answer("Слишком короткий адрес 🤔 Напиши подробнее:")
        return
    await state.update_data(address=address)
    await state.set_state(OrderState.waiting_for_payment)
    await message.answer(
        f"📍 Запомнил: <i>{address}</i>\n💳 Выбери способ оплаты:", 
        reply_markup=payment_kb()
    )

# === ИСПРАВЛЕНИЕ: Добавлены session, user, bot для мгновенного создания заказа ===
@router.callback_query(OrderState.waiting_for_payment, F.data.startswith("order:pay:"))
async def choose_payment(callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, bot: Bot):
    pay_value = callback.data.split(":")[-1]
    pay_label = PAYMENT_LABELS.get(pay_value)
    
    if pay_label is None:
        await callback.answer("Неизвестный способ оплаты", show_alert=True)
        return

    # === МГНОВЕННОЕ ОФОРМЛЕНИЕ ДЛЯ НАЛИЧНЫХ ===
    if pay_value == "cash":
        data = await state.get_data()
        cart = data.get("cart", {})
        if not cart:
            await state.set_state(None)
            await callback.answer("Корзина пуста 😔", show_alert=True)
            return
        
        items = []
        items_lines = []
        total = 0.0
        for key, item in cart.items():
            dish = await get_dish(session, int(key))
            if dish is None or not dish.is_active:
                await state.set_state(None)
                await callback.message.answer(f"😔 Блюдо «{item['name']}» больше недоступно. Обнови корзину.")
                await callback.answer("Есть недоступное блюдо", show_alert=True)
                return
            qty = item["qty"]
            items.append((dish.id, qty, dish.price))
            items_lines.append(f"• {dish.name} — {qty} шт. × {dish.price:.2f} ₽ = {qty * dish.price:.2f} ₽")
            total += qty * dish.price
        
        order = await create_order(
            session=session, user_pk=user.id, total_sum=round(total, 2),
            address=data["address"], payment_method=pay_label, items=items,
        )
        logger.info("Создан заказ №%s пользователем %s на сумму %.2f ₽", order.id, user.telegram_id, order.total_sum)
        
        await save_cart(state, {})
        await state.set_state(None)
        
        delivered = await notify_admins(bot, order, user, items_lines)
        
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
            
        if delivered == 0:
            await callback.message.answer(
                f"✅ Заказ №{order.id} сохранён в базе, но администраторы "
                f"не получили уведомление. Свяжись с персоналом напрямую.",
                reply_markup=main_menu_kb()
            )
        else:
            await callback.message.answer(
                f"✅ Заказ №{order.id} принят!\n"
                f"💰 Сумма: {order.total_sum:.2f} ₽\n"
                f"📍 {order.address}\n"
                f"💳 {pay_label}\n"
                f"Скоро свяжемся с тобой для подтверждения 🍕",
                reply_markup=main_menu_kb(),
            )
        await callback.answer("Заказ оформлен!")
        return  # Прерываем выполнение, чтобы не показывать экран подтверждения

    # === ДЛЯ ОСТАЛЬНЫХ СПОСОБОВ ОПЛАТЫ (Карта, Онлайн) ===
    await state.update_data(payment=pay_label)
    await state.set_state(OrderState.waiting_for_confirm)
    
    data = await state.get_data()
    cart = data.get("cart", {})
    lines = ["🧾 <b>Проверь заказ:</b>", ""]
    for item in cart.values():
        lines.append(f"• {item['name']} — {item['qty']} шт. × {item['price']:.2f} ₽ = {item['qty'] * item['price']:.2f} ₽")
    lines += ["", f"💰 Итого: <b>{cart_sum(cart):.2f} ₽</b>", f"📍 Адрес/стол: <i>{data['address']}</i>", f"💳 Оплата: <i>{pay_label}</i>"]
    
    await callback.message.answer("\n".join(lines), reply_markup=confirm_order_kb())
    await callback.answer()

@router.callback_query(OrderState.waiting_for_confirm, F.data == "order:reselect_pay")
async def reselect_payment(callback: CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_for_payment)
    await callback.message.answer("💳 Выбери способ оплаты:", reply_markup=payment_kb())
    await callback.answer()

@router.callback_query(OrderState.waiting_for_confirm, F.data == "order:cancel_confirm")
async def cancel_confirmation(callback: CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_for_address)
    await callback.message.delete()
    await callback.message.answer("❌ Оформление отменено. Корзина сохранена.", reply_markup=main_menu_kb())
    await callback.answer()

@router.callback_query(OrderState.waiting_for_confirm, F.data == "order:confirm")
async def confirm_order(callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, bot: Bot):
    data = await state.get_data()
    cart = data.get("cart", {})
    if not cart:
        await state.set_state(None)
        await callback.answer("Корзина пуста 😔", show_alert=True)
        return
    
    items = []
    items_lines = []
    total = 0.0
    for key, item in cart.items():
        dish = await get_dish(session, int(key))
        if dish is None or not dish.is_active:
            await state.set_state(None)
            await callback.message.answer(f"😔 Блюдо «{item['name']}» больше недоступно. Обнови корзину.")
            await callback.answer("Есть недоступное блюдо", show_alert=True)
            return
        qty = item["qty"]
        items.append((dish.id, qty, dish.price))
        items_lines.append(f"• {dish.name} — {qty} шт. × {dish.price:.2f} ₽ = {qty * dish.price:.2f} ₽")
        total += qty * dish.price
    
    order = await create_order(
        session=session, user_pk=user.id, total_sum=round(total, 2),
        address=data["address"], payment_method=data["payment"], items=items,
    )
    logger.info("Создан заказ №%s пользователем %s на сумму %.2f ₽", order.id, user.telegram_id, order.total_sum)
    
    await save_cart(state, {})
    await state.set_state(None)
    
    delivered = await notify_admins(bot, order, user, items_lines)
    
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
        
    if delivered == 0:
        await callback.message.answer(
            f"✅ Заказ №{order.id} сохранён в базе, но администраторы "
            f"не получили уведомление. Свяжись с персоналом напрямую."
        )
    else:
        await callback.message.answer(
            f"✅ Заказ №{order.id} принят!\n"
            f"💰 Сумма: {order.total_sum:.2f} ₽\n"
            f"📍 {order.address}\n"
            f"💳 {order.payment_method}\n"
            f"Скоро свяжемся с тобой для подтверждения 🍕",
            reply_markup=main_menu_kb(),
        )
    await callback.answer("Заказ оформлен!")