from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

# --- Группы ---
class GroupCreate(BaseModel):
    name: str = Field(..., example="Общежитие №5, комната 302", description="Название группы")

class GroupResponse(BaseModel):
    id: int
    name: str
    invite_code: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- Задачи ---
class TaskCreate(BaseModel):
    title: str = Field(..., example="Вынести мусор", description="Название задачи")
    frequency_days: int = Field(default=7, ge=1, example=7, description="Периодичность в днях")

class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, example="Помыть пол")
    frequency_days: Optional[int] = Field(None, ge=1)
    assigned_to_telegram_id: Optional[int] = Field(None, description="Telegram ID нового исполнителя")

class TaskResponse(BaseModel):
    id: int
    title: str
    frequency_days: int
    assigned_to_telegram_id: Optional[int] = None
    group_id: int
    is_active: bool
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True

# --- Пользователи (для отображения в группе) ---
class UserInGroup(BaseModel):
    telegram_id: int
    username: Optional[str] = None
    
    class Config:
        from_attributes = True