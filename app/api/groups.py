# app/api/groups.py
import random
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert
from typing import List
from app.database import get_db
from app.models import Group, User, group_members
from app.schemas import GroupCreate, GroupResponse, UserInGroup, MemberAdd
from app.auth import get_current_user

router = APIRouter(prefix="/groups", tags=["Groups"])

@router.post("/", response_model=GroupResponse)
async def create_group(
    group_data: GroupCreate, 
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    invite_code = f"HT-{random.randint(1000, 9999)}"
    new_group = Group(name=group_data.name, invite_code=invite_code)
    db.add(new_group)
    await db.flush() 
    
    # Находим ID пользователя
    stmt_user = select(User.id).where(User.telegram_id == current_user["telegram_id"])
    res_user = await db.execute(stmt_user)
    user_id = res_user.scalar_one_or_none()
    
    if not user_id:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    # Добавляем связь MANY-TO-MANY
    await db.execute(insert(group_members).values(user_id=user_id, group_id=new_group.id))
    await db.commit()
    await db.refresh(new_group)
    return new_group

@router.get("/", response_model=List[GroupResponse])
async def get_groups(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Получает список групп, где пользователь является участником."""
    # Ищем ID пользователя
    stmt_uid = select(User.id).where(User.telegram_id == current_user["telegram_id"])
    uid_res = await db.execute(stmt_uid)
    user_id = uid_res.scalar_one_or_none()
    
    if not user_id:
        return []

    # Ищем группы через связующую таблицу
    stmt = (
        select(Group)
        .join(group_members, Group.id == group_members.c.group_id)
        .where(group_members.c.user_id == user_id)
    )
    result = await db.execute(stmt)
    return result.scalars().all()

@router.post("/members/", response_model=UserInGroup)
async def add_member(
    member_data: MemberAdd,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Добавляет участника в группу по имени/username."""
    # 1. Проверяем, что текущий юзер уже в этой группе
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == member_data.group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к группе")

    # 2. Ищем или создаем пользователя по username
    stmt_find = select(User).where(User.username == member_data.user_name)
    res_find = await db.execute(stmt_find)
    target_user = res_find.scalar_one_or_none()

    if not target_user:
        # Создаем нового пользователя-бота (без telegram_id, т.к. он не авторизован)
        # Генерируем уникальный telegram_id для внутреннего использования
        import time
        fake_tid = int(time.time()) * 1000 + random.randint(0, 999)
        target_user = User(telegram_id=fake_tid, username=member_data.user_name)
        db.add(target_user)
        await db.flush()

    # 3. Добавляем связь
    try:
        await db.execute(insert(group_members).values(user_id=target_user.id, group_id=member_data.group_id))
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Участник уже в группе")

    await db.refresh(target_user)
    return target_user

@router.get("/{group_id}/members", response_model=List[UserInGroup])
async def get_group_members(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")
        
    stmt_members = (
        select(User)
        .join(group_members, User.id == group_members.c.user_id)
        .where(group_members.c.group_id == group_id)
    )
    result = await db.execute(stmt_members)
    return result.scalars().all()