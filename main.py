import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from config import BOT_TOKEN
from database import init_db
from middlewares.registration import DbSessionMiddleware, RegistrationMiddleware
from handlers.admin.promote import router as promote_router
from handlers.admin.panel import router as admin_panel_router
from handlers.admin.menu_crud import router as menu_crud_router  # <--- ДОБАВЛЕНО
from handlers.user.cart import router as cart_router
from handlers.user.menu import router as menu_router
from handlers.user.order import router as order_router
from handlers.user.start import router as start_router
from handlers.user.help import router as help_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

dp.message.middleware(DbSessionMiddleware())
dp.message.middleware(RegistrationMiddleware())
dp.callback_query.middleware(DbSessionMiddleware())
dp.callback_query.middleware(RegistrationMiddleware())

dp.include_router(promote_router)
dp.include_router(admin_panel_router)
dp.include_router(menu_crud_router)  # <--- ДОБАВЛЕНО
dp.include_router(cart_router)
dp.include_router(menu_router)
dp.include_router(order_router)
dp.include_router(start_router)
dp.include_router(help_router)

async def main():
    await init_db()
    logger.info("База данных инициализирована.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен")