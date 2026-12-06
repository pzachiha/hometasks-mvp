from datetime import datetime, date, timedelta
from calendar import monthrange
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models import Task, User, GroupMember
from app.schemas import TaskCreate, TaskResponse, TaskUpdate
from app.auth import get_current_user


router = APIRouter(prefix="/tasks", tags=["Tasks"])


async def ensure_group_member(
    db: AsyncSession,
    group_id: int,
    current_user: dict
):
    stmt = (
        select(GroupMember)
        .join(User, User.id == GroupMember.user_id)
        .where(
            User.telegram_id == current_user["telegram_id"],
            GroupMember.group_id == group_id
        )
    )

    membership = (await db.execute(stmt)).scalar_one_or_none()

    if not membership:
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")


async def get_task_for_member(
    db: AsyncSession,
    task_id: int,
    current_user: dict
):
    stmt = (
        select(Task)
        .join(GroupMember, GroupMember.group_id == Task.group_id)
        .join(User, User.id == GroupMember.user_id)
        .where(
            Task.id == task_id,
            User.telegram_id == current_user["telegram_id"]
        )
    )

    task = (await db.execute(stmt)).scalar_one_or_none()

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Задача не найдена или нет доступа"
        )

    return task


async def next_member(
    db: AsyncSession,
    group_id: int,
    current_id
):
    stmt = (
        select(User.telegram_id)
        .join(GroupMember, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group_id)
        .order_by(User.id)
    )

    rows = (await db.execute(stmt)).scalars().all()

    if not rows:
        return None

    if current_id not in rows:
        return rows[0]

    return rows[(rows.index(current_id) + 1) % len(rows)]


def next_due(task: Task, completed_date: date):
    unit = task.recurrence_unit or "week"
    interval = max(1, task.recurrence_interval or 1)
    base = max(task.due_date or completed_date, completed_date)

    if unit == "day":
        return base + timedelta(days=interval)

    if unit == "month":
        month_index = base.year * 12 + base.month - 1 + interval
        year, month = divmod(month_index, 12)
        month += 1

        return date(
            year,
            month,
            min(base.day, monthrange(year, month)[1])
        )

    days = task.weekdays or [base.weekday()]

    for offset in range(1, 7 * interval + 1):
        candidate = base + timedelta(days=offset)
        weeks_from_base = (
            (candidate - (task.due_date or base)).days // 7
        )

        if (
            candidate.weekday() in days
            and weeks_from_base % interval == 0
        ):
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
        raise HTTPException(
            status_code=422,
            detail="Дни недели должны быть от 0 до 6"
        )

    if task_data.recurrence_unit == "week" and not task_data.weekdays:
        raise HTTPException(
            status_code=422,
            detail="Для недельной задачи выберите день недели"
        )

    if task_data.assigned_to_telegram_id is not None:
        stmt = (
            select(GroupMember)
            .join(User, User.id == GroupMember.user_id)
            .where(
                User.telegram_id == task_data.assigned_to_telegram_id,
                GroupMember.group_id == group_id
            )
        )

        if not (await db.execute(stmt)).scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail="Исполнитель не состоит в этой группе"
            )

    unit_days = {"day": 1, "week": 7, "month": 30}

    task = Task(
        title=task_data.title.strip(),
        frequency_days=(
            unit_days[task_data.recurrence_unit]
            * task_data.recurrence_interval
        ),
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
        .where(
            Task.group_id == group_id,
            Task.is_active.is_(True)
        )
        .order_by(Task.due_date, Task.id)
    )

    return result.scalars().all()


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    update_data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    task = await get_task_for_member(db, task_id, current_user)

    if update_data.title is not None:
        title = update_data.title.strip()

        if not title:
            raise HTTPException(status_code=422, detail="Название не может быть пустым")

        task.title = title

    if update_data.completed_at is not None:
        completed = update_data.completed_at

        task.completed_at = completed
        task.due_date = next_due(task, completed.date())

        if task.auto_rotate:
            task.assigned_to_telegram_id = await next_member(
                db,
                task.group_id,
                task.assigned_to_telegram_id
            )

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

    stmt = (
        select(User.telegram_id)
        .join(GroupMember, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group_id)
        .order_by(User.id)
    )

    ids = (await db.execute(stmt)).scalars().all()

    if not ids:
        raise HTTPException(status_code=400, detail="В группе нет участников")

    result = await db.execute(
        select(Task)
        .where(
            Task.group_id == group_id,
            Task.is_active.is_(True)
        )
        .order_by(Task.id)
    )

    tasks = result.scalars().all()

    if not tasks:
        return {"message": "Нет активных задач для распределения"}

    for index, task in enumerate(tasks):
        task.assigned_to_telegram_id = ids[index % len(ids)]

    await db.commit()

    return {
        "message": (
            f"{len(tasks)} задач распределено по очереди "
            f"между {len(ids)} участниками"
        )
    }
