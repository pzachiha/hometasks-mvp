# app/schemas.py
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date

class GroupCreate(BaseModel):
    name: str = Field(..., example="Комната 302")

class GroupResponse(BaseModel):
    id: int
    name: str
    invite_code: str
    created_at: datetime
    class Config:
        from_attributes = True

class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    frequency_days: int = 7
    assigned_to_telegram_id: Optional[int] = None
    due_date: Optional[date] = None
    recurrence_unit: str = "week"
    recurrence_interval: int = Field(1, ge=1, le=52)
    weekdays: List[int] = Field(default_factory=list)
    auto_rotate: bool = False

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    frequency_days: Optional[int] = None
    assigned_to_telegram_id: Optional[int] = None
    completed_at: Optional[datetime] = None

class TaskResponse(BaseModel):
    id: int
    title: str
    frequency_days: int
    assigned_to_telegram_id: Optional[int] = None
    group_id: int
    is_active: bool
    completed_at: Optional[datetime] = None
    due_date: Optional[date] = None
    recurrence_unit: str = "week"
    recurrence_interval: int = 1
    weekdays: List[int] = Field(default_factory=list)
    auto_rotate: bool = False
    class Config:
        from_attributes = True

class UserInGroup(BaseModel):
    id: int
    telegram_id: int
    username: Optional[str] = None
    class Config:
        from_attributes = True

class MemberAdd(BaseModel):
    group_id: int
    user_name: str