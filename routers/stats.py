from fastapi import APIRouter
from database import tasks_db


router = APIRouter(
    prefix="/stats",
    tags=["stats"]
)


@router.get("/")
async def get_tasks_stats() -> dict:

    by_quadrant = {
        "Q1": len([task for task in tasks_db if task["quadrant"] == "Q1"]),
        "Q2": len([task for task in tasks_db if task["quadrant"] == "Q2"]),
        "Q3": len([task for task in tasks_db if task["quadrant"] == "Q3"]),
        "Q4": len([task for task in tasks_db if task["quadrant"] == "Q4"])
    }

    completed = len([task for task in tasks_db if task["completed"]])
    pending = len([task for task in tasks_db if not task["completed"]])

    return {
        "total_tasks": len(tasks_db),
        "by_quadrant": by_quadrant,
        "by_status": {
            "completed": completed,
            "pending": pending
        }
    }