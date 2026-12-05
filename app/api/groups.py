# app/api/groups.py
import random
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert, delete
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
    stmt_find = select(User).where(User.username.ilike(member_data.user_name))
    res_find = await db.execute(stmt_find)
    target_user = res_find.scalar_one_or_none()

    if not target_user:
        # Создаём "виртуального" пользователя для тех, кто не авторизован в боте
        # Генерируем уникальный ID, чтобы не нарушать unique constraint
        fake_tid = abs(hash(member_data.user_name + str(member_data.group_id))) 
        target_user = User(
            telegram_id=fake_tid, 
            username=member_data.user_name
        )
        db.add(target_user)
        await db.flush() # Важно: получить ID до коммита

    # 3. Добавляем связь
    try:
        await db.execute(insert(group_members).values(
            user_id=target_user.id, 
            group_id=member_data.group_id
        ))
        await db.commit()
    except Exception as e:
        await db.rollback()
        # Если связь уже есть - это не ошибка, а штатная ситуация
        if "duplicate key" in str(e).lower() or "unique" in str(e).lower():
            return target_user 
        raise HTTPException(status_code=400, detail=str(e))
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

    # app/api/groups.py
@router.delete("/{group_id}")
async def delete_group(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Удаляет группу и все связи участников."""
    # Проверяем доступ
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")

    # Удаляем связи участников
    await db.execute(delete(group_members).where(group_members.c.group_id == group_id))
    
    # Удаляем саму группу
    stmt_group = select(Group).where(Group.id == group_id)
    res = await db.execute(stmt_group)
    group = res.scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Группа не найдена")
        
    await db.delete(group)
    await db.commit()
    
    return {"message": "Группа удалена"}

# app/api/groups.py
@router.delete("/{group_id}/members/{user_id}")
async def remove_member(
    group_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Удаляет участника из группы."""
    # Проверяем права: только создатель или админ может удалять (для MVP - любой участник)
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")

    # Удаляем связь
    result = await db.execute(
        delete(group_members).where(
            group_members.c.group_id == group_id,
            group_members.c.user_id == user_id
        )
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Участник не найден в группе")
        
    await db.commit()
    return {"message": "Участник удален"}