import uuid
from datetime import date, datetime

from pydantic import BaseModel


class StatusCounts(BaseModel):
    scheduled: int = 0
    completed: int = 0
    cancelled: int = 0
    no_show: int = 0

    @property
    def total(self) -> int:
        return self.scheduled + self.completed + self.cancelled + self.no_show


class DailyCount(BaseModel):
    date: date
    scheduled: int


class OutcomeRates(BaseModel):
    window_days: int
    counts: StatusCounts
    # no_show / (completed + no_show); None when there were no attended-or-missed visits
    no_show_rate: float | None
    # cancelled / all appointments in the window; None when the window is empty
    cancellation_rate: float | None


class ProviderUtilization(BaseModel):
    provider_id: uuid.UUID
    full_name: str
    booked_minutes: int
    capacity_minutes: int
    utilization: float  # booked / capacity, 0..1


class DashboardSummary(BaseModel):
    generated_at: datetime
    total_patients: int
    active_providers: int
    today: StatusCounts
    upcoming_7d: list[DailyCount]
    last_30d: OutcomeRates
    provider_utilization_7d: list[ProviderUtilization]
