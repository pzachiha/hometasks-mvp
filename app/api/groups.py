import secrets
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Group, GroupMember, User, Task
from app.schemas import GroupCreate, GroupResponse, UserInGroup, GroupJoin
from app.auth import get_current_user


router = APIRouter(prefix="/groups", tags=["Groups"])


async def get_db_user(db: AsyncSession, telegram_id: int):
    result = await db.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    return user


@router.post("/", response_model=GroupResponse)
async def create_group(
    group_data: GroupCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user = await get_db_user(db, current_user["telegram_id"])

    new_group = Group(
        name=group_data.name.strip(),
        invite_code="HT-" + secrets.token_hex(4).upper()
    )

    db.add(new_group)
    await db.flush()

    db.add(
        GroupMember(
            user_id=user.id,
            group_id=new_group.id
        )
    )

    await db.commit()
    await db.refresh(new_group)

    return new_group


@router.get("/", response_model=List[GroupResponse])
async def get_groups(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    stmt = (
        select(Group)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .join(User, User.id == GroupMember.user_id)
        .where(User.telegram_id == current_user["telegram_id"])
        .order_by(Group.id)
    )

    result = await db.execute(stmt)
    return result.scalars().unique().all()


@router.post("/join", response_model=GroupResponse)
async def join_group(
    data: GroupJoin,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user = await get_db_user(db, current_user["telegram_id"])

    result = await db.execute(
        select(Group).where(Group.invite_code == data.invite_code.strip())
    )
    group = result.scalar_one_or_none()

    if not group:
        raise HTTPException(status_code=404, detail="Группа с таким кодом не найдена")

    existing = await db.execute(
        select(GroupMember).where(
            GroupMember.user_id == user.id,
            GroupMember.group_id == group.id
        )
    )

    if not existing.scalar_one_or_none():
        db.add(
            GroupMember(
                user_id=user.id,
                group_id=group.id
            )
        )
        await db.commit()

    return group


@router.get("/{group_id}/members", response_model=List[UserInGroup])
async def get_group_members(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user = await get_db_user(db, current_user["telegram_id"])

    access = await db.execute(
        select(GroupMember).where(
            GroupMember.user_id == user.id,
            GroupMember.group_id == group_id
        )
    )

    if not access.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")

    stmt = (
        select(User)
        .join(GroupMember, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group_id)
        .order_by(User.id)
    )

    result = await db.execute(stmt)
    return result.scalars().all()


@router.delete("/{group_id}")
async def delete_group(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user = await get_db_user(db, current_user["telegram_id"])

    access = await db.execute(
        select(GroupMember).where(
            GroupMember.user_id == user.id,
            GroupMember.group_id == group_id
        )
    )

    if not access.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")

    group_result = await db.execute(
        select(Group).where(Group.id == group_id)
    )
    group = group_result.scalar_one_or_none()

    if not group:
        raise HTTPException(status_code=404, detail="Группа не найдена")

    # Удаляем задачи и связи только этой группы.
    await db.execute(delete(Task).where(Task.group_id == group_id))
    await db.execute(
        delete(GroupMember).where(GroupMember.group_id == group_id)
    )
    await db.delete(group)
    await db.commit()

    return {"message": "Группа удалена"}
