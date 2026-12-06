# app/api/groups.py
import random
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from app.database import get_db
from app.models import Group, User
from app.schemas import GroupCreate, GroupResponse, UserInGroup, MemberAdd
from app.auth import get_current_user
from sqlalchemy import update

router = APIRouter(prefix="/groups", tags=["Groups"])


@router.post("/", response_model=GroupResponse)
async def create_group(
    group_data: GroupCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Сначала обязательно находим создателя
    stmt_user = select(User).where(
        User.telegram_id == current_user["telegram_id"]
    )
    result = await db.execute(stmt_user)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Пользователь не найден. Попробуйте перезапустить приложение."
        )

    invite_code = f"HT-{random.randint(1000, 9999)}"

    new_group = Group(
        name=group_data.name,
        invite_code=invite_code
    )

    db.add(new_group)
    await db.flush()

    # Создатель автоматически становится участником
    user.group_id = new_group.id

    await db.commit()
    await db.refresh(new_group)

    return new_group


@router.get("/", response_model=List[GroupResponse])
async def get_groups(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    stmt_uid = select(User.id, User.group_id).where(User.telegram_id == current_user["telegram_id"])
    uid_res = await db.execute(stmt_uid)
    user_row = uid_res.first()
    
    if not user_row or not user_row.group_id:
        return []

    stmt = select(Group).where(Group.id == user_row.group_id)
    result = await db.execute(stmt)
    return result.scalars().all()

@router.post("/members/", response_model=UserInGroup)
async def add_member(
    member_data: MemberAdd,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Проверяем доступ текущего юзера
    stmt_check = select(User).where(
        User.telegram_id == current_user["telegram_id"],
        User.group_id == member_data.group_id
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к группе")

    # Ищем или создаем участника
    stmt_find = select(User).where(User.username.ilike(member_data.user_name))
    res_find = await db.execute(stmt_find)
    target_user = res_find.scalar_one_or_none()

    if not target_user:
        import time
        fake_tid = abs(hash(member_data.user_name + str(member_data.group_id) + str(time.time())))
        target_user = User(telegram_id=fake_tid, username=member_data.user_name, group_id=member_data.group_id)
        db.add(target_user)
    else:
        target_user.group_id = member_data.group_id
        
    await db.commit()
    await db.refresh(target_user)
    return target_user

@router.get("/{group_id}/members", response_model=List[UserInGroup])
async def get_group_members(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Простая проверка доступа
    stmt_check = select(User).where(
        User.telegram_id == current_user["telegram_id"],
        User.group_id == group_id
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")
        
    # Получаем всех участников группы
    stmt_members = select(User).where(User.group_id == group_id)
    result = await db.execute(stmt_members)
    return result.scalars().all()

@router.delete("/{group_id}")
async def delete_group(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    stmt_check = select(User).where(
        User.telegram_id == current_user["telegram_id"],
        User.group_id == group_id
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")

    # Сбрасываем group_id у всех участников вместо удаления пользователей
    await db.execute(
        update(User).where(User.group_id == group_id).values(group_id=None)
    )
    
    stmt_group = select(Group).where(Group.id == group_id)
    res = await db.execute(stmt_group)
    group = res.scalar_one_or_none()
    if group:
        await db.delete(group)
        
    await db.commit()
    return {"message": "Группа удалена"}


@router.delete("/{group_id}/members/{user_id}")
async def remove_group_member(
    group_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Проверяем, что текущий пользователь состоит в группе
    stmt = select(User).where(
        User.telegram_id == current_user["telegram_id"],
        User.group_id == group_id
    )
    current = (await db.execute(stmt)).scalar_one_or_none()

    if current is None:
        raise HTTPException(status_code=403, detail="Нет доступа к группе")

    target_stmt = select(User).where(
        User.id == user_id,
        User.group_id == group_id
    )
    target = (await db.execute(target_stmt)).scalar_one_or_none()

    if target is None:
        raise HTTPException(status_code=404, detail="Участник не найден")

    if target.telegram_id == current.telegram_id:
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить самого себя"
        )

    target.group_id = None

    await db.commit()

    return {"message": "Участник удалён"}
