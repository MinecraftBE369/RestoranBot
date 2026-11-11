import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
# from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from config import BOT_TOKEN #, PROXY_URL

# === ИМПОРТЫ БД И РОУТЕРОВ ===
# Импортируем функцию создания таблиц из папки database
from database import init_db

from middlewares.registration import DbSessionMiddleware, RegistrationMiddleware

# Импортируем роутеры из папок handlers

from handlers.admin.promote import router as promote_router
from handlers.admin.panel import router as admin_panel_router
from handlers.user.cart import router as cart_router
from handlers.user.menu import router as menu_router
from handlers.user.order import router as order_router
from handlers.user.start import router as start_router

# Настраиваем логирование чтобы видеть в консоли, что происходит в боте
logging.basicConfig(
    level=logging.INFO,  # показываем все важные события от INFO и выше
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# === СОЗДАНИЕ ОБЪЕКТА БОТА С ПРОКСИ ===
# session = AiohttpSession(proxy=PROXY_URL)
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML)) # session=session, 

# === ХРАНИЛИЩЕ FSM ===
storage = MemoryStorage()

# === ДИСПЕТЧЕР ===
dp = Dispatcher(storage=storage)

# ====== ПОДКЛЮЧЕНИЕ MIDDLEWARE ======
# Middleware подключаются к диспетчеру для обработки сообщений и колбэков
# Порядок важен: DbSessionMiddleware должен быть первым (открывает сессию БД)
dp.message.middleware(DbSessionMiddleware())
dp.message.middleware(RegistrationMiddleware())

dp.callback_query.middleware(DbSessionMiddleware())
dp.callback_query.middleware(RegistrationMiddleware())

# === ИНИЦИАЛИЗАЦИЯ РОУТЕРОВ ===
# Подключаем роутеры к диспетчеру, чтобы бот знал, где искать хендлеры
dp.include_router(promote_router)
dp.include_router(admin_panel_router)
dp.include_router(cart_router)
dp.include_router(menu_router)
dp.include_router(order_router)
dp.include_router(start_router)

# === ГЛАВНАЯ ФУНКЦИЯ ДЛЯ ЗАПУСКА БОТА ===
async def main():
    # Инициализируем БД (создаём таблицы, если их ещё нет)
    await init_db()
    logger.info("База данных инициализирована.")

    # Запускаем опрос сервера Telegram
    await dp.start_polling(bot)

# === ЗАПУСК БОТА ===
if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен")