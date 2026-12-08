from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case
from datetime import datetime, timezone, date

from models import Task, User, UserRole
from database import get_async_session
from dependencies import get_current_user
from schemas import TimingStatsResponse
from utils import calculate_days_until_deadline


router = APIRouter(
    prefix="/stats",
    tags=["statistics"]
)

@router.get("/")
async def get_tasks_stats(
    db: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):

    query = select(func.count(Task.id))

    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)

    total_result = await db.execute(query)
    total_tasks = total_result.scalar() or 0

    quadrant_query = select(
        Task.quadrant,
        func.count(Task.id).label("count")
    ).group_by(Task.quadrant)

    if current_user.role != UserRole.ADMIN:
        quadrant_query = quadrant_query.where(
            Task.user_id == current_user.id
        )

    quadrant_result = await db.execute(quadrant_query)

    by_quadrant = {
        "Q1": 0,
        "Q2": 0,
        "Q3": 0,
        "Q4": 0
    }

    for row in quadrant_result:
        by_quadrant[row.quadrant] = row.count

    status_query = select(
        func.count(
            case((Task.completed == True, 1))
        ).label("completed"),
        func.count(
            case((Task.completed == False, 1))
        ).label("pending")
    )

    if current_user.role != UserRole.ADMIN:
        status_query = status_query.where(
            Task.user_id == current_user.id
        )

    status_result = await db.execute(status_query)
    status_row = status_result.one()

    return {
        "total_tasks": total_tasks,
        "by_quadrant": by_quadrant,
        "by_status": {
            "completed": status_row.completed,
            "pending": status_row.pending
        }
    }

@router.get("/timing", response_model=TimingStatsResponse)
async def get_deadline_stats(
    db: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):

    now_utc = datetime.now(timezone.utc)

    conditions = []

    if current_user.role != UserRole.ADMIN:
        conditions.append(Task.user_id == current_user.id)

    statement = select(
        func.coalesce(
            func.sum(
                case(
                    (
                        (Task.completed == True)
                        & (Task.completed_at <= Task.deadline_at)
                        & (Task.deadline_at.is_not(None)),
                        1
                    ),
                    else_=0
                )
            ),
            0
        ).label("completed_on_time"),

        func.coalesce(
            func.sum(
                case(
                    (
                        (Task.completed == True)
                        & (Task.completed_at > Task.deadline_at)
                        & (Task.deadline_at.is_not(None)),
                        1
                    ),
                    else_=0
                )
            ),
            0
        ).label("completed_late"),

        func.coalesce(
            func.sum(
                case(
                    (
                        (Task.completed == False)
                        & (Task.deadline_at > now_utc),
                        1
                    ),
                    else_=0
                )
            ),
            0
        ).label("on_plan_pending"),

        func.coalesce(
            func.sum(
                case(
                    (
                        (Task.completed == False)
                        & (Task.deadline_at <= now_utc),
                        1
                    ),
                    else_=0
                )
            ),
            0
        ).label("overtime_pending")

    ).select_from(Task)

    if conditions:
        statement = statement.where(*conditions)

    result = await db.execute(statement)
    stats_row = result.one()

    return TimingStatsResponse(
        completed_on_time=stats_row.completed_on_time,
        completed_late=stats_row.completed_late,
        on_plan_pending=stats_row.on_plan_pending,
        overtime_pending=stats_row.overtime_pending
    )

@router.get("/deadlines")
async def get_pending_deadlines(
    db: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):

    query = select(Task).where(Task.completed == False)

    if current_user.role != UserRole.ADMIN:
        query = query.where(Task.user_id == current_user.id)

    query = query.order_by(Task.deadline_at)

    result = await db.execute(query)
    tasks = result.scalars().all()

    return [
        {
            "title": task.title,
            "description": task.description,
            "start_date": task.created_at,
            "deadline_at": task.deadline_at,
            "days_remaining": calculate_days_until_deadline(
                task.deadline_at
            )
        }
        for task in tasks
    ]