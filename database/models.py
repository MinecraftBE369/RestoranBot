from sqlalchemy import Column, Integer, BigInteger, String, DateTime, Float, Boolean, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime

# Статусы заказа (см. ТЗ п.3: new -> in_progress -> ready -> completed, + cancelled)
STATUS_NEW = "new"
STATUS_IN_PROGRESS = "in_progress"
STATUS_READY = "ready"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

# Человекочитаемые названия статусов для кнопок и сообщений
STATUS_LABELS = {
    STATUS_NEW: "🆕 Новый",
    STATUS_IN_PROGRESS: "🔥 В работе",
    STATUS_READY: "✅ Готово",
    STATUS_COMPLETED: "🏁 Завершён",
    STATUS_CANCELLED: "❌ Отменён",
}

STATUS_ICONS = {
    STATUS_NEW: "🆕 Новый",
    STATUS_IN_PROGRESS: "🔥 В работе",
    STATUS_READY: "✅ Готово",
    STATUS_COMPLETED: "🏁 Завершён",
    STATUS_CANCELLED: "❌ Отменён",
}

# Базовый класс для всех моделей — от него наследуем таблицы
class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    name = Column(String, nullable=True)
    username = Column(String, nullable=True)
    first_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    role = Column(String, default="client")
    registered_at = Column(DateTime, default=datetime.now)
    orders = relationship("Order", back_populates="user")

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True, autoincrement=True)
    emoji = Column(String, nullable=True, default="📂")  # Смайлик для категории
    name = Column(String, unique=True, nullable=False)
    description = Column(String, nullable=True)
    dishes = relationship("Dish", back_populates="category")

class Dish(Base):
    __tablename__ = "dishes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    price = Column(Float, nullable=False)
    photo_url = Column(String, nullable=True)
    photo_file_id = Column(String, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    category = relationship("Category", back_populates="dishes")

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, default=STATUS_NEW, nullable=False, index=True)
    total_sum = Column(Float, nullable=False)
    address = Column(String, nullable=True)
    payment_method = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    user = relationship("User", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    dish_id = Column(Integer, ForeignKey("dishes.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    price_at_order = Column(Float, nullable=False)
    order = relationship("Order", back_populates="items")
    dish = relationship("Dish")