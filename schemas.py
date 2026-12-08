from pydantic import BaseModel, Field, ConfigDict, computed_field
from typing import Optional
from datetime import datetime

from utils import calculate_days_until_deadline


class TaskBase(BaseModel):

    title: str = Field(
        ...,
        min_length=3,
        max_length=100
    )

    description: Optional[str] = Field(
        None,
        max_length=500
    )

    is_important: bool

    deadline_at: Optional[datetime] = None


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):

    title: Optional[str] = Field(
        None,
        min_length=3,
        max_length=100
    )

    description: Optional[str] = Field(
        None,
        max_length=500
    )

    is_important: Optional[bool] = None

    completed: Optional[bool] = None

    deadline_at: Optional[datetime] = None


class TaskResponse(TaskBase):

    id: int

    is_urgent: bool

    quadrant: str

    completed: bool = False

    created_at: datetime

    completed_at: Optional[datetime] = None

    user_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def days_until_deadline(self) -> Optional[int]:
        return calculate_days_until_deadline(self.deadline_at)

    @computed_field
    @property
    def status_message(self) -> str:

        if self.completed:
            if (
                self.deadline_at is not None
                and self.completed_at is not None
                and self.completed_at > self.deadline_at
            ):
                return "Задача завершена с нарушением срока"

            return "Задача выполнена"

        days = self.days_until_deadline

        if days is None:
            return "Дедлайн не установлен"

        if days < 0:
            return "Задача просрочена"

        return "Все идет по плану!"


class TimingStatsResponse(BaseModel):

    completed_on_time: int

    completed_late: int

    on_plan_pending: int

    overtime_pending: int