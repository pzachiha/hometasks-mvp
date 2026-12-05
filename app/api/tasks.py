from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from typing import List
from app.database import get_db
from app.models import Task, User, group_members
from app.schemas import TaskCreate, TaskUpdate, TaskResponse
from app.auth import get_current_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])

# app/api/tasks.py
@router.post("/group/{group_id}", response_model=TaskResponse)
async def create_task(
    group_id: int,
    task_data: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # 1. Проверяем доступ через новую таблицу group_members
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")

    # 2. Создаём задачу. assigned_to_telegram_id может быть None
    new_task = Task(
        title=task_data.title,
        frequency_days=task_data.frequency_days,
        group_id=group_id,
        assigned_to_telegram_id=task_data.assigned_to_telegram_id 
    )
    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)
    return new_task

@router.get("/group/{group_id}", response_model=List[TaskResponse])
async def get_tasks(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Получает все активные задачи группы."""
    stmt = select(Task).where(Task.group_id == group_id, Task.is_active == True)
    result = await db.execute(stmt)
    return result.scalars().all()

@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    task_data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Редактирует задачу (название, частоту, исполнителя)."""
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
        
    # Проверка прав (упрощенная: любой участник группы может редактировать)
    # В реальном проекте лучше проверить group_id задачи
    
    if task_data.title is not None:
        task.title = task_data.title
    if task_data.frequency_days is not None:
        task.frequency_days = task_data.frequency_days
        
    # Если меняем исполнителя по Telegram ID
    if task_data.assigned_to_telegram_id is not None:
        task.assigned_to_telegram_id = task_data.assigned_to_telegram_id
        
    await db.commit()
    await db.refresh(task)
    return task

@router.delete("/{task_id}")
async def delete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Удаляет задачу (мягкое удаление через is_active=False)."""
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
        
    task.is_active = False
    await db.commit()
    return {"message": "Задача удалена"}

@router.put("/{task_id}/skip", response_model=TaskResponse)
async def skip_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Пропускает задачу: сбрасывает текущего исполнителя."""
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
        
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
    """
    Перераспределяет все активные задачи группы между участниками по кругу.
    """
    # 1. Получаем список участников группы (сортируем по ID для стабильности)
    stmt_users = select(User).where(User.group_id == group_id).order_by(User.telegram_id)
    res_users = await db.execute(stmt_users)
    members = res_users.scalars().all()
    
    if len(members) < 2:
        raise HTTPException(status_code=400, detail="Нужно минимум 2 участника для ротации")
        
    member_ids = [m.telegram_id for m in members]
    
    # 2. Получаем все активные задачи группы
    stmt_tasks = select(Task).where(Task.group_id == group_id, Task.is_active == True)
    res_tasks = await db.execute(stmt_tasks)
    tasks = res_tasks.scalars().all()
    
    if not tasks:
        raise HTTPException(status_code=404, detail="Нет активных задач для ротации")
        
    # 3. Назначаем исполнителей по кругу
    for i, task in enumerate(tasks):
        next_assignee_id = member_ids[i % len(member_ids)]
        task.assigned_to_telegram_id = next_assignee_id
        task.completed_at = None # Сбрасываем статус выполнения при новой ротации
        
    await db.commit()
    
    return {
        "message": f"Задачи перераспределены между {len(members)} участниками",
        "tasks_count": len(tasks)
    }