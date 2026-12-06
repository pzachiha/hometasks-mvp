from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.models import Task, User, GroupMember
from app.auth import get_current_user


router = APIRouter(prefix="/stats", tags=["Stats"])


@router.get("/group/{group_id}")
async def get_group_stats(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Проверяем, что текущий пользователь состоит в этой группе.
    access_stmt = (
        select(GroupMember)
        .join(User, User.id == GroupMember.user_id)
        .where(
            User.telegram_id == current_user["telegram_id"],
            GroupMember.group_id == group_id
        )
    )

    access = (await db.execute(access_stmt)).scalar_one_or_none()

    if not access:
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")

    stmt = (
        select(
            User.telegram_id,
            User.username,
            func.count(Task.id).label("completed_count")
        )
        .join(GroupMember, GroupMember.user_id == User.id)
        .outerjoin(
            Task,
            (Task.assigned_to_telegram_id == User.telegram_id)
            & (Task.group_id == group_id)
            & (Task.completed_at.isnot(None))
        )
        .where(GroupMember.group_id == group_id)
        .group_by(User.telegram_id, User.username)
        .order_by(User.id)
    )

    result = await db.execute(stmt)

    return [
        {
            "telegram_id": row.telegram_id,
            "username": row.username,
            "completed_count": row.completed_count
        }
        for row in result.all()
    ]
