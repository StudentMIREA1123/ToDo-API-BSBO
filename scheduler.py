from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from database import AsyncSessionLocal
from models import Task

from utils import (
    calculate_urgency,
    determine_quadrant
)

async def update_task_urgency():

    print("Запуск автоматического обновления срочности задач...")

    async with AsyncSessionLocal() as db:

        try:
            result = await db.execute(
                select(Task).where(Task.completed == False)
            )

            tasks = result.scalars().all()

            updated_count = 0

            for task in tasks:

                new_urgency = calculate_urgency(
                    task.deadline_at
                )

                new_quadrant = determine_quadrant(
                    task.is_important,
                    new_urgency
                )

                if (
                    task.is_urgent != new_urgency
                    or task.quadrant != new_quadrant
                ):

                    task.is_urgent = new_urgency
                    task.quadrant = new_quadrant

                    updated_count += 1

            if updated_count > 0:
                await db.commit()

            print(
                f"Обновлено задач: {updated_count} "
                f"из {len(tasks)}"
            )

        except Exception as e:
            print(f"Ошибка при обновлении срочности: {e}")
            await db.rollback()


def start_scheduler():

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        update_task_urgency,
        trigger="cron",
        hour=9,
        minute=0,
        id="update_urgency",
        name="Обновление срочности задач",
        replace_existing=True
    )

    scheduler.start()

    print("Планировщик задач запущен")

    return scheduler