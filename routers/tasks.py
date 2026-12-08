from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from datetime import datetime, date, time, timedelta, timezone

from database import get_async_session
from models import Task, User, UserRole
from schemas import TaskCreate, TaskUpdate, TaskResponse
from dependencies import get_current_user
from utils import calculate_urgency, determine_quadrant


router = APIRouter(prefix="/tasks", tags=["tasks"])


def check_task_access(task: Task, user: User):
    if user.role != UserRole.ADMIN and task.user_id != user.id:
        raise HTTPException(status_code=403, detail="Нет доступа к этой задаче")


@router.get("", response_model=List[TaskResponse])
async def get_all_tasks(db: AsyncSession = Depends(get_async_session),
                        current_user: User = Depends(get_current_user)):
    query = select(Task)
    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)
    result = await db.execute(query)
    return result.scalars().all()

@router.get("/quadrant/{quadrant}", response_model=List[TaskResponse])
async def get_tasks_by_quadrant(quadrant: str,
                                db: AsyncSession = Depends(get_async_session),
                                current_user: User = Depends(get_current_user)):
    if quadrant not in ["Q1", "Q2", "Q3", "Q4"]:
        raise HTTPException(status_code=400, detail="Неверный квадрант. Используйте: Q1, Q2, Q3, Q4")
    query = select(Task).where(Task.quadrant == quadrant)
    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/search", response_model=List[TaskResponse])
async def search_tasks(q: str = Query(..., min_length=2),
                       db: AsyncSession = Depends(get_async_session),
                       current_user: User = Depends(get_current_user)):
    keyword = f"%{q.lower()}%"
    query = select(Task).where(Task.title.ilike(keyword) | Task.description.ilike(keyword))
    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)
    result = await db.execute(query)
    tasks = result.scalars().all()
    if not tasks:
        raise HTTPException(status_code=404, detail="По данному запросу ничего не найдено")
    return tasks

@router.get("/status/{status}", response_model=List[TaskResponse])
async def get_tasks_by_status(status: str,
                              db: AsyncSession = Depends(get_async_session),
                              current_user: User = Depends(get_current_user)):
    if status not in ["completed", "pending"]:
        raise HTTPException(status_code=404, detail="Недопустимый статус. Используйте completed или pending")
    query = select(Task).where(Task.completed == (status == "completed"))
    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/today", response_model=List[TaskResponse])
async def get_tasks_today(db: AsyncSession = Depends(get_async_session),
                          current_user: User = Depends(get_current_user)):
    today = date.today()
    start_of_day = datetime.combine(today, time.min, tzinfo=timezone.utc)
    end_of_day = start_of_day + timedelta(days=1)
    query = select(Task).where(Task.completed == False,
                               Task.deadline_at >= start_of_day,
                               Task.deadline_at < end_of_day)
    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)
    result = await db.execute(query)
    return result.scalars().all()

@router.get("/{task_id}", response_model=TaskResponse)
async def get_task_by_id(task_id: int,
                         db: AsyncSession = Depends(get_async_session),
                         current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    check_task_access(task, current_user)
    return task

@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(task: TaskCreate,
                      db: AsyncSession = Depends(get_async_session),
                      current_user: User = Depends(get_current_user)):
    is_urgent = calculate_urgency(task.deadline_at)
    quadrant = determine_quadrant(task.is_important, is_urgent)
    new_task = Task(
        title=task.title,
        description=task.description,
        is_important=task.is_important,
        is_urgent=is_urgent,
        quadrant=quadrant,
        deadline_at=task.deadline_at,
        completed=False,
        user_id=current_user.id
    )
    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)
    return new_task

@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, task_update: TaskUpdate,
                      db: AsyncSession = Depends(get_async_session),
                      current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    check_task_access(task, current_user)
    update_data = task_update.model_dump(exclude_unset=True)

    for field in ["title", "is_important", "deadline_at", "completed"]:
        if field in update_data and update_data[field] is None:
            raise HTTPException(status_code=422, detail=f"Поле {field} не может быть пустым")

    for field, value in update_data.items():
        setattr(task, field, value)

    if "deadline_at" in update_data or "is_important" in update_data:
        task.is_urgent = calculate_urgency(task.deadline_at)
        task.quadrant = determine_quadrant(task.is_important, task.is_urgent)

    if update_data.get("completed") is True:
        task.completed_at = datetime.now(timezone.utc)
    elif update_data.get("completed") is False:
        task.completed_at = None

    await db.commit()
    await db.refresh(task)
    return task

@router.patch("/{task_id}/complete", response_model=TaskResponse)
async def complete_task(task_id: int,
                        db: AsyncSession = Depends(get_async_session),
                        current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    check_task_access(task, current_user)
    task.completed = True
    task.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)
    return task

@router.delete("/{task_id}", status_code=status.HTTP_200_OK)
async def delete_task(task_id: int,
                      db: AsyncSession = Depends(get_async_session),
                      current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    check_task_access(task, current_user)
    deleted_task_info = {"id": task.id, "title": task.title}
    await db.delete(task)
    await db.commit()
    return {"message": "Задача успешно удалена", **deleted_task_info}