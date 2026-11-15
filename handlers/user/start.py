import logging
from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import User
from database.repository import create_user
from states.registration import RegistrationState
from keyboards.reply import main_menu_kb, contact_share_kb, remove_kb
from config import ADMINS_IDS

logger = logging.getLogger(__name__)
router = Router(name="start")

def is_admin_tg_id(tg_id: int) -> bool:
    return tg_id in ADMINS_IDS

async def show_main_menu(message: Message, user: User):
    if user.role == "admin" or is_admin_tg_id(user.telegram_id):
        from keyboards.inline import admin_main_kb
        await message.answer(
            f"👋 Привет, {user.name}!\n"
            f"Ты зарегистрирован как <b>администратор</b>. 🛠\n"
            f"Выбери раздел:",
            reply_markup=admin_main_kb(),
        )
    else:
        await message.answer(
            f"👋 Привет, {user.name}! Рад тебя видеть 🍕\n"
            f"Что будем делать?",
            reply_markup=main_menu_kb(),
        )

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, session: AsyncSession, user: User | None, bot: Bot):
    await state.set_state(None)
    if user is None:
        return
    await show_main_menu(message, user)

@router.message(RegistrationState.waiting_for_name, F.text & ~F.text.startswith("/"))
async def process_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(RegistrationState.waiting_for_phone)
    await message.answer(
        "📱 Отлично! Теперь отправь свой номер телефона.\n"
        "Можно напечатать (например: <code>+7 999 123-45-67</code>)\n"
        "или нажать кнопку «📤 Отправить контакт» ниже ⬇️",
        reply_markup=contact_share_kb(),
    )

@router.message(RegistrationState.waiting_for_phone, F.contact)
async def process_phone_contact(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    await _finish_registration(
        message=message, state=state, session=session,
        name=data.get("name") or message.from_user.first_name,
        phone=message.contact.phone_number,
    )

@router.message(RegistrationState.waiting_for_phone, F.text & ~F.text.startswith("/"))
async def process_phone_text(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    phone = message.text.strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        await message.answer("❌ Похоже, это не номер телефона. Попробуй ещё раз.")
        return
    await _finish_registration(
        message=message, state=state, session=session,
        name=data.get("name"), phone=phone,
    )

async def _finish_registration(message: Message, state: FSMContext, session: AsyncSession, name: str, phone: str):
    data = await state.get_data()
    role = data.get("role", "client")
    
    # Вот здесь мы передаем все аргументы явно
    new_user = await create_user(
        session=session,
        telegram_id=message.from_user.id,
        name=name,
        phone=phone,
        role=role,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    
    await state.set_state(None)
    logger.info("Зарегистрирован новый пользователь: %s (%s), роль=%s", new_user.telegram_id, new_user.name, new_user.role)
    await message.answer(
        f"✅ Регистрация завершена!\nИмя: {new_user.name}\nТелефон: {new_user.phone}\nРоль: {new_user.role}",
        reply_markup=remove_kb,
    )
    await show_main_menu(message, new_user)

@router.callback_query(F.data == "nav:main")
async def cb_nav_main(callback: CallbackQuery, user: User):
    await callback.message.edit_reply_markup(reply_markup=None)
    await show_main_menu(callback.message, user)
    await callback.answer()