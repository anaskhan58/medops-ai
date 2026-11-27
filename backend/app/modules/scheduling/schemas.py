import uuid
from datetime import date, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.scheduling.models import AppointmentStatus, VisitType


class ProviderCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    specialty: str = Field(min_length=1, max_length=80)
    department: str = Field(min_length=1, max_length=80)


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    specialty: str
    department: str
    is_active: bool


class PatientBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str


class AppointmentCreate(BaseModel):
    patient_id: uuid.UUID
    provider_id: uuid.UUID
    start_at: AwareDatetime  # naive datetimes rejected with 422
    duration_minutes: int = Field(default=30, ge=10, le=120)
    visit_type: VisitType = VisitType.CONSULTATION
    notes: str | None = Field(default=None, max_length=500)


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    visit_type: VisitType
    notes: str | None
    patient: PatientBrief
    provider: ProviderOut
    created_at: datetime


class AppointmentPage(BaseModel):
    items: list[AppointmentOut]
    total: int
    limit: int
    offset: int


class Slot(BaseModel):
    start_at: datetime
    end_at: datetime


class Availability(BaseModel):
    provider_id: uuid.UUID
    date: date
    slot_minutes: int
    slots: list[Slot]
