import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import AwareDatetime

from app.core.deps import AdminUser, CurrentUser, DbSession, OpsUser
from app.modules.scheduling import service
from app.modules.scheduling.models import AppointmentStatus
from app.modules.scheduling.schemas import (
    AppointmentCreate,
    AppointmentOut,
    AppointmentPage,
    AppointmentStatusUpdate,
    Availability,
    ProviderCreate,
    ProviderOut,
)

providers_router = APIRouter(prefix="/providers", tags=["scheduling"])
appointments_router = APIRouter(prefix="/appointments", tags=["scheduling"])


@providers_router.get("", response_model=list[ProviderOut])
def list_providers(db: DbSession, _user: CurrentUser) -> list[ProviderOut]:
    return [ProviderOut.model_validate(p) for p in service.list_providers(db)]


@providers_router.post("", response_model=ProviderOut, status_code=status.HTTP_201_CREATED)
def create_provider(body: ProviderCreate, db: DbSession, admin: AdminUser) -> ProviderOut:
    return ProviderOut.model_validate(service.create_provider(db, body, admin))


@providers_router.get("/{provider_id}/availability", response_model=Availability)
def provider_availability(
    provider_id: uuid.UUID,
    db: DbSession,
    _user: CurrentUser,
    day: Annotated[date, Query(alias="date")],
    slot_minutes: Annotated[int, Query(ge=10, le=120)] = 30,
) -> Availability:
    slots = service.availability(db, provider_id, day, slot_minutes)
    return Availability(provider_id=provider_id, date=day, slot_minutes=slot_minutes, slots=slots)


@appointments_router.get("", response_model=AppointmentPage)
def list_appointments(
    db: DbSession,
    _user: CurrentUser,
    provider_id: uuid.UUID | None = None,
    patient_id: uuid.UUID | None = None,
    status_: Annotated[AppointmentStatus | None, Query(alias="status")] = None,
    start_from: AwareDatetime | None = None,
    start_to: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AppointmentPage:
    items, total = service.list_appointments(
        db,
        provider_id=provider_id,
        patient_id=patient_id,
        status=status_,
        start_from=start_from,
        start_to=start_to,
        limit=limit,
        offset=offset,
    )
    return AppointmentPage(
        items=[AppointmentOut.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@appointments_router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def book_appointment(body: AppointmentCreate, db: DbSession, user: OpsUser) -> AppointmentOut:
    return AppointmentOut.model_validate(service.book_appointment(db, body, user))


@appointments_router.get("/{appointment_id}", response_model=AppointmentOut)
def get_appointment(appointment_id: uuid.UUID, db: DbSession, _user: CurrentUser) -> AppointmentOut:
    return AppointmentOut.model_validate(service.get_appointment(db, appointment_id))


@appointments_router.patch("/{appointment_id}/status", response_model=AppointmentOut)
def change_status(
    appointment_id: uuid.UUID, body: AppointmentStatusUpdate, db: DbSession, user: OpsUser
) -> AppointmentOut:
    return AppointmentOut.model_validate(
        service.change_status(db, appointment_id, body.status, user)
    )
