# Reply-клавиатуры (нативные кнопки Telegram под полем ввода)
# По ТЗ п.5: весь интерфейс на нативных возможностях Telegram, без внешних ссылок.

from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove


# Главное меню клиента: «🍔 Меню», «🛒 Корзина», «📞 Помощь/Связь»
def main_menu_kb(user_role: str = "client") -> ReplyKeyboardMarkup:
    """Главное меню клиента или админа."""
    kb_rows = [
        [
            KeyboardButton(text="🍔 Меню"),
            KeyboardButton(text="🛒 Корзина"),
        ],
        [KeyboardButton(text="📞 Помощь/Связь")],
    ]
    
    # Добавляем кнопку админки, если пользователь — администратор
    if user_role == "admin":
        kb_rows.insert(0, [KeyboardButton(text="🛠 Админ-панель")])
        
    return ReplyKeyboardMarkup(
        keyboard=kb_rows,
        resize_keyboard=True,
        input_field_placeholder="Выбери раздел...",
    )


# Кнопка «Отмена» для шагов оформления заказа / добавления блюд
def cancel_kb() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    return kb


# Contact Keyboard — кнопка «Поделиться контактом» для быстрого ввода телефона
def contact_share_kb() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📤 Отправить контакт", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    return kb


# Убирает клавиатуру (после завершения регистрации/заказа)
remove_kb = ReplyKeyboardRemove()
