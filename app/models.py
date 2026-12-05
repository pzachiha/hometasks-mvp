from sqlalchemy import Column, Integer, BigInteger, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.sql import func
from app.database import Base

class Group(Base):
    __tablename__ = "groups"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    invite_code = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False) 
    username = Column(String)
    group_id = Column(Integer, ForeignKey("groups.id"))

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    frequency_days = Column(Integer, default=7)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    is_active = Column(Boolean, default=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)