from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from typing import List
from app.database import get_db
from app.models import Task, User, group_members
from app.schemas import TaskCreate, TaskUpdate, TaskResponse
from app.auth import get_current_user
from datetime import datetime

router = APIRouter(prefix="/tasks", tags=["Tasks"])

@router.post("/group/{group_id}", response_model=TaskResponse)
async def create_task(
    group_id: int,
    task_data: TaskCreate, # Убедись, что в схеме есть assigned_to_telegram_id: Optional[int] = None
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Проверка доступа
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == (select(User.id).where(User.telegram_id == current_user["telegram_id"]))
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа")

    # Создаем задачу
    new_task = Task(
        title=task_data.title,
        frequency_days=task_data.frequency_days,
        group_id=group_id,
        assigned_to_telegram_id=task_data.assigned_to_telegram_id # Может быть None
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
    update_data: dict, # Принимаем сырой dict, так как фронт шлет разное
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    stmt = select(Task).where(Task.id == task_id)
    res = await db.execute(stmt)
    task = res.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    
    # Безопасное обновление полей
    if "completed_at" in update_data:
        try:
            # Парсим ISO формат от JS
            task.completed_at = datetime.fromisoformat(update_data["completed_at"].replace("Z", "+00:00"))
        except Exception:
            task.completed_at = datetime.utcnow() # Фоллбек на текущее время
            
    if "title" in update_data:
        task.title = update_data["title"]
        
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

# app/api/tasks.py
@router.post("/group/{group_id}/rotate")
async def rotate_tasks(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Перераспределяет задачи по кругу между участниками группы."""
    
    # 1. Получаем ID текущего пользователя
    stmt_uid = select(User.id).where(User.telegram_id == current_user["telegram_id"])
    uid_res = await db.execute(stmt_uid)
    user_id = uid_res.scalar_one_or_none()
    
    if not user_id:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    # 2. Проверяем доступ к группе через связующую таблицу
    stmt_check = select(group_members.c.user_id).where(
        group_members.c.group_id == group_id,
        group_members.c.user_id == user_id
    )
    if not (await db.execute(stmt_check)).scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к этой группе")

    # 3. Получаем ВСЕХ участников группы (их telegram_id)
    stmt_members = (
        select(User.telegram_id)
        .join(group_members, User.id == group_members.c.user_id)
        .where(group_members.c.group_id == group_id)
        .order_by(User.id) # Важно: сортировка для стабильности порядка
    )
    res_members = await db.execute(stmt_members)
    member_tids = [row[0] for row in res_members.all()]

    if len(member_tids) < 1:
        raise HTTPException(status_code=400, detail="В группе нет участников для назначения")

    # 4. Получаем активные задачи без исполнителя ИЛИ все активные задачи (зависит от логики)
    # Обычно ротация переназначает ВСЕ активные задачи
    stmt_tasks = select(Task).where(
        Task.group_id == group_id, 
        Task.is_active == True
    )
    res_tasks = await db.execute(stmt_tasks)
    tasks = res_tasks.scalars().all()

    if not tasks:
        return {"message": "Нет активных задач для ротации"}

    # 5. Назначаем по кругу
    for i, task in enumerate(tasks):
        # Берем telegram_id участника по индексу
        assignee_tid = member_tids[i % len(member_tids)]
        task.assigned_to_telegram_id = assignee_tid
        task.completed_at = None # Сброс выполнения при новой ротации
        
    await db.commit()
    
    return {
        "message": f"Задачи перераспределены между {len(member_tids)} участниками",
        "tasks_count": len(tasks)
    }