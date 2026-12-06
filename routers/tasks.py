from fastapi import APIRouter, HTTPException, Query, Response, status
from schemas import TaskBase, TaskCreate, TaskUpdate, TaskResponse
from database import tasks_db
from datetime import datetime
router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
    responses={404: {"description": "Task not found"}}
)


@router.get("")
async def get_all_tasks() -> dict:
    return {
        "count": len(tasks_db),
        "tasks": tasks_db
    }

@router.get("/quadrant/{quadrant}")
async def get_tasks_by_quadrant(quadrant: str) -> dict:

    if quadrant not in ["Q1", "Q2", "Q3", "Q4"]:
        raise HTTPException(
            status_code=400,
            detail="Неверный квадрант. Используйте: Q1, Q2, Q3, Q4"
        )

    filtered_tasks = [
        task for task in tasks_db
        if task["quadrant"] == quadrant
    ]

    return {
        "quadrant": quadrant,
        "count": len(filtered_tasks),
        "tasks": filtered_tasks
    }

@router.get("/status/{status}")
async def get_tasks_by_status(status: str) -> dict:

    if status not in ["completed", "pending"]:
        raise HTTPException(
            status_code=404,
            detail="Статус не найден. Используйте completed или pending"
        )

    if status == "completed":
        filtered_tasks = [
            task for task in tasks_db
            if task["completed"]
        ]
    else:
        filtered_tasks = [
            task for task in tasks_db
            if not task["completed"]
        ]

    return {
        "status": status,
        "count": len(filtered_tasks),
        "tasks": filtered_tasks
    }

@router.get("/search")
async def search_tasks(q: str = Query(..., min_length=2)) -> dict:

    query = q.strip().lower()

    if len(query) < 2:
        raise HTTPException(
            status_code=422,
            detail="Поисковый запрос должен содержать минимум 2 символа"
        )

    filtered_tasks = [
        task for task in tasks_db
        if query in task["title"].lower()
        or query in (task["description"] or "").lower()
    ]

    if not filtered_tasks:
        raise HTTPException(
            status_code=404,
            detail="Задачи по данному запросу не найдены"
        )

    return {
        "query": q,
        "count": len(filtered_tasks),
        "tasks": filtered_tasks
    }

@router.get("/{task_id}")
async def get_task_by_id(task_id: int) -> dict:

    for task in tasks_db:
        if task["id"] == task_id:
            return task

    raise HTTPException(
        status_code=404,
        detail="Задача не найдена"
    )

@router.post("")
async def create_task(task: TaskCreate) -> dict:

    new_task = task.model_dump()

    new_task["id"] = max(
        (item["id"] for item in tasks_db),
        default=0
    ) + 1

    new_task["created_at"] = datetime.now()
    tasks_db.append(new_task)
    return {
        "message": "Запись успешно создана!",
        "task": new_task
    }

@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, task_update: TaskUpdate) -> TaskResponse:

    task = next((
        task for task in tasks_db
        if task["id"] == task_id
    ), None)

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Задача не найдена"
        )

    update_data = task_update.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        task[field] = value

    if "is_important" in update_data or "is_urgent" in update_data:
        if task["is_important"] and task["is_urgent"]:
            task["quadrant"] = "Q1"
        elif task["is_important"] and not task["is_urgent"]:
            task["quadrant"] = "Q2"
        elif not task["is_important"] and task["is_urgent"]:
            task["quadrant"] = "Q3"
        else:
            task["quadrant"] = "Q4"

    return task

@router.patch("/{task_id}/complete", response_model=TaskResponse)
async def complete_task(task_id: int) -> TaskResponse:

    task = next((
        task for task in tasks_db
        if task["id"] == task_id
    ), None)

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Задача не найдена"
        )

    task["completed"] = True
    task["completed_at"] = datetime.now()

    return task

@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_task(task_id: int):

    task = next((
        task for task in tasks_db
        if task["id"] == task_id
    ), None)

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Задача не найдена"
        )

    tasks_db.remove(task)

    return Response(status_code=status.HTTP_204_NO_CONTENT)