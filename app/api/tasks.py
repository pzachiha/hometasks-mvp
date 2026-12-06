from datetime import datetime, date, timedelta
from calendar import monthrange
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import Task, User
from app.schemas import TaskCreate, TaskResponse
from app.auth import get_current_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])


async def ensure_group_member(db: AsyncSession, group_id: int, current_user: dict):
    """Проверяет, состоит ли текущий пользователь в указанной группе."""
    stmt = select(User).where(
        User.telegram_id == current_user["telegram_id"],
        User.group_id == group_id
    )
    if not (await db.execute(stmt)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")


async def get_task_for_member(db: AsyncSession, task_id: int, current_user: dict):
    """Получает задачу и проверяет, что она принадлежит группе текущего пользователя."""
    # Сначала находим группу пользователя
    user_stmt = select(User.group_id).where(User.telegram_id == current_user["telegram_id"])
    user_res = await db.execute(user_stmt)
    user_group_id = user_res.scalar_one_or_none()

    if not user_group_id:
        raise HTTPException(status_code=403, detail="Пользователь не состоит ни в одной группе")

    # Получаем задачу только если она из той же группы
    stmt = select(Task).where(Task.id == task_id, Task.group_id == user_group_id)
    task = (await db.execute(stmt)).scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена или нет доступа")
    return task


async def next_member(db: AsyncSession, group_id: int, current_id):
    """Находит следующего участника в группе для авто-ротации."""
    rows = (await db.execute(
        select(User.telegram_id)
        .where(User.group_id == group_id)
        .order_by(User.id)
    )).scalars().all()
    
    if not rows:
        return None
    if current_id not in rows:
        return rows[0]
    return rows[(rows.index(current_id) + 1) % len(rows)]


def next_due(task: Task, completed_date: date):
    """Вычисляет следующую дату выполнения задачи."""
    unit, interval = task.recurrence_unit or "week", max(1, task.recurrence_interval or 1)
    
    if unit == "day":
        return max(task.due_date or completed_date, completed_date) + timedelta(days=interval)
        
    if unit == "month":
        base = max(task.due_date or completed_date, completed_date)
        month_index = base.year * 12 + base.month - 1 + interval
        year, month = divmod(month_index, 12)
        month += 1
        return date(year, month, min(base.day, monthrange(year, month)[1]))
        
    # Для недельной задачи — ближайший выбранный день после выполнения
    base = max(task.due_date or completed_date, completed_date)
    days = task.weekdays or [base.weekday()]
    for offset in range(1, 7 * interval + 1):
        candidate = base + timedelta(days=offset)
        weeks_from_base = (candidate - (task.due_date or base)).days // 7
        if candidate.weekday() in days and weeks_from_base % interval == 0:
            return candidate
    return base + timedelta(days=7 * interval)


@router.post("/group/{group_id}", response_model=TaskResponse)
async def create_task(
    group_id: int, 
    task_data: TaskCreate, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    await ensure_group_member(db, group_id, current_user)
    
    if task_data.recurrence_unit not in ("day", "week", "month"):
        raise HTTPException(status_code=422, detail="Неверная периодичность")
    if any(day not in range(7) for day in task_data.weekdays):
        raise HTTPException(status_code=422, detail="Дни недели должны быть от 0 до 6")
    if task_data.recurrence_unit == "week" and not task_data.weekdays:
        raise HTTPException(status_code=422, detail="Для недельной задачи выберите день недели")
        
    # Проверяем, что назначенный исполнитель состоит в этой группе
    if task_data.assigned_to_telegram_id is not None:
        stmt = select(User).where(
            User.telegram_id == task_data.assigned_to_telegram_id,
            User.group_id == group_id
        )
        if not (await db.execute(stmt)).scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Исполнитель не состоит в этой группе")
            
    unit_days = {"day": 1, "week": 7, "month": 30}
    task = Task(
        title=task_data.title.strip(), 
        frequency_days=unit_days[task_data.recurrence_unit] * task_data.recurrence_interval,
        group_id=group_id, 
        assigned_to_telegram_id=task_data.assigned_to_telegram_id,
        due_date=task_data.due_date or date.today(), 
        recurrence_unit=task_data.recurrence_unit,
        recurrence_interval=task_data.recurrence_interval, 
        weekdays=task_data.weekdays,
        auto_rotate=task_data.auto_rotate
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task


@router.get("/group/{group_id}", response_model=List[TaskResponse])
async def get_tasks(
    group_id: int, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    await ensure_group_member(db, group_id, current_user)
    result = await db.execute(
        select(Task)
        .where(Task.group_id == group_id, Task.is_active.is_(True))
        .order_by(Task.due_date, Task.id)
    )
    return result.scalars().all()


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int, 
    update_data: dict, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    task = await get_task_for_member(db, task_id, current_user)
    
    if "title" in update_data:
        task.title = str(update_data["title"]).strip()[:160]
        
    if "completed_at" in update_data and update_data["completed_at"]:
        raw = update_data["completed_at"]
        completed = datetime.fromisoformat(raw.replace("Z", "+00:00")) if isinstance(raw, str) else datetime.utcnow()
        task.completed_at = completed
        task.due_date = next_due(task, completed.date())
        
        if task.auto_rotate:
            task.assigned_to_telegram_id = await next_member(db, task.group_id, task.assigned_to_telegram_id)
            
    await db.commit()
    await db.refresh(task)
    return task


@router.delete("/{task_id}")
async def delete_task(
    task_id: int, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    task = await get_task_for_member(db, task_id, current_user)
    task.is_active = False
    await db.commit()
    return {"message": "Задача удалена"}


@router.put("/{task_id}/skip", response_model=TaskResponse)
async def skip_task(
    task_id: int, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    task = await get_task_for_member(db, task_id, current_user)
    task.assigned_to_telegram_id = None
    await db.commit()
    await db.refresh(task)
    return task


@router.post("/group/{group_id}/rotate")
async def rotate_tasks(
    group_id: int, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    await ensure_group_member(db, group_id, current_user)
    
    # Получаем список участников группы по старому полю group_id
    ids = (await db.execute(
        select(User.telegram_id)
        .where(User.group_id == group_id)
        .order_by(User.id)
    )).scalars().all()
    
    if not ids:
        raise HTTPException(status_code=400, detail="В группе нет участников")
        
    rows = (await db.execute(
        select(Task)
        .where(Task.group_id == group_id, Task.is_active.is_(True))
        .order_by(Task.id)
    )).scalars().all()
    
    if not rows:
        return {"message": "Нет активных задач для распределения"}
        
    for index, task in enumerate(rows):
        task.assigned_to_telegram_id = ids[index % len(ids)]
        
    await db.commit()
    return {"message": f"{len(rows)} задач распределено по очереди между {len(ids)} участниками"}