from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Task, User
from app.auth import get_current_user

router = APIRouter(prefix="/stats", tags=["Stats"])

@router.get("/group/{group_id}")
async def get_group_stats(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Возвращает статистику выполненных задач по пользователям."""
    # Считаем задачи, где completed_at не NULL
    stmt = (
        select(
            User.telegram_id, 
            User.username, 
            func.count(Task.id).label("completed_count")
        )
        .join(Task, User.telegram_id == Task.assigned_to_telegram_id)
        .where(User.group_id == group_id, Task.completed_at.isnot(None))
        .group_by(User.telegram_id, User.username)
    )
    
    result = await db.execute(stmt)
    stats = [{"telegram_id": r[0], "username": r[1], "completed_count": r[2]} for r in result.all()]
    return stats