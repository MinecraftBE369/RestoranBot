import logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

logger = logging.getLogger(__name__)
router = Router(name="help")

@router.message(Command("help"))
async def cmd_help(message: Message):
    """Выдает справку по всем командам бота."""
    text = (
        "ℹ️ <b>Справка по командам бота:</b>\n\n"
        "/start - Запустить бота / Главное меню\n"
        "/menu - Открыть меню блюд\n"
        "/cart - Показать корзину\n"
        "/help - Эта справка\n\n"
        "💡 Также ты можешь использовать кнопки под полем ввода!"
    )
    await message.answer(text)