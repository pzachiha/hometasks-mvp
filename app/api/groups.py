from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import random
from app.database import get_db
from app.models import Group, User
from app.schemas import GroupCreate, GroupResponse, UserInGroup
from app.auth import get_current_user
from typing import List

router = APIRouter(prefix="/groups", tags=["Groups"])

@router.post("/", response_model=GroupResponse)
async def create_group(
    group_data: GroupCreate, 
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Создает новую группу. Создатель автоматически становится участником."""
    invite_code = f"HT-{random.randint(1000, 9999)}"
    
    new_group = Group(name=group_data.name, invite_code=invite_code)
    db.add(new_group)
    await db.flush()  # Получаем ID группы
    
    # Добавляем создателя как первого участника
    new_member = User(
        telegram_id=current_user["telegram_id"],
        username=current_user.get("username"),
        group_id=new_group.id
    )
    db.add(new_member)
    await db.commit()
    await db.refresh(new_group)
    
    return new_group

@router.get("/{group_id}/members", response_model=List[UserInGroup])
async def get_group_members(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Получает список участников группы."""
    # Проверка: существует ли группа и является ли текущий юзер её участником
    stmt = select(User).where(User.group_id == group_id, User.telegram_id == current_user["telegram_id"])
    result = await db.execute(stmt)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Доступ запрещен или группа не найдена")
        
    stmt_members = select(User).where(User.group_id == group_id)
    result_members = await db.execute(stmt_members)
    members = result_members.scalars().all()
    
    return members