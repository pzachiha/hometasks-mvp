# app/api/groups.py
import random
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert
from typing import List
from app.database import get_db
from app.models import Group, User, group_members
from app.schemas import GroupCreate, GroupResponse, UserInGroup
from app.auth import get_current_user

router = APIRouter(prefix="/groups", tags=["Groups"])

@router.post("/", response_model=GroupResponse)
async def create_group(
    group_data: GroupCreate, 
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Создает новую группу и добавляет текущего пользователя как участника."""
    invite_code = f"HT-{random.randint(1000, 9999)}"
    
    new_group = Group(name=group_data.name, invite_code=invite_code)
    db.add(new_group)
    await db.flush() 
    
    # Находим ID пользователя в БД по telegram_id
    stmt_user = select(User.id).where(User.telegram_id == current_user["telegram_id"])
    res_user = await db.execute(stmt_user)
    user_id = res_user.scalar_one_or_none()
    
    if not user_id:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    # Добавляем связь в таблицу group_members
    await db.execute(insert(group_members).values(user_id=user_id, group_id=new_group.id))
    
    await db.commit()
    await db.refresh(new_group)
    return new_group

@router.get("/{group_id}/members", response_model=List[UserInGroup])
async def get_group_members(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Получает список участников конкретной группы."""
    # Проверяем доступ текущего пользователя к этой группе
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    has_access = (await db.execute(stmt_check)).scalar_one_or_none()
    
    if not has_access:
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")
        
    # Получаем всех участников
    stmt_members = (
        select(User)
        .join(group_members, User.id == group_members.c.user_id)
        .where(group_members.c.group_id == group_id)
    )
    result = await db.execute(stmt_members)
    members = result.scalars().all()
    
    return members