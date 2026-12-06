from datetime import datetime, date
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    invite_code: str
    created_at: Optional[datetime] = None


class GroupJoin(BaseModel):
    invite_code: str = Field(min_length=1, max_length=100)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    frequency_days: Optional[int] = 7
    assigned_to_telegram_id: Optional[int] = None
    due_date: Optional[date] = None

    recurrence_unit: str = "week"
    recurrence_interval: int = Field(default=1, ge=1)
    weekdays: List[int] = Field(default_factory=list)
    auto_rotate: bool = False


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=160)
    completed_at: Optional[datetime] = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    frequency_days: Optional[int] = None
    assigned_to_telegram_id: Optional[int] = None
    group_id: int
    is_active: Optional[bool] = True
    completed_at: Optional[datetime] = None
    due_date: Optional[date] = None
    recurrence_unit: str = "week"
    recurrence_interval: int = 1
    weekdays: List[int] = Field(default_factory=list)
    auto_rotate: bool = False


class UserInGroup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    username: Optional[str] = None
