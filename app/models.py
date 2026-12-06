# app/models.py
from sqlalchemy import Column, Integer, BigInteger, String, DateTime, Boolean, ForeignKey, Text, Table, Date, JSON
from sqlalchemy.sql import func
from app.base import Base

# Таблица связи "многие ко многим"
group_members = Table(
    'group_members',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('group_id', Integer, ForeignKey('groups.id'), primary_key=True)
)

class Group(Base):
    __tablename__ = "groups"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    invite_code = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True) # Уникален глобально
    username = Column(String, nullable=True)
    
    # Связь с группами через промежуточную таблицу
    groups = None # Можно добавить relationship позже, если понадобится

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    frequency_days = Column(Integer, default=7)  # legacy compatibility
    due_date = Column(Date, nullable=True)
    recurrence_unit = Column(String(16), nullable=False, default="week")
    recurrence_interval = Column(Integer, nullable=False, default=1)
    weekdays = Column(JSON, nullable=False, default=list)
    auto_rotate = Column(Boolean, nullable=False, default=False)
    assigned_to_telegram_id = Column(BigInteger, ForeignKey("users.telegram_id"), nullable=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    is_active = Column(Boolean, default=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)