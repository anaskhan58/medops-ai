import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.deps import CurrentUser, DbSession, OpsUser
from app.modules.patients import service
from app.modules.patients.schemas import PatientCreate, PatientOut, PatientPage, PatientUpdate

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("", response_model=PatientPage)
def list_patients(
    db: DbSession,
    _user: CurrentUser,
    q: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PatientPage:
    items, total = service.list_patients(db, q, limit, offset)
    return PatientPage(
        items=[PatientOut.model_validate(p) for p in items], total=total, limit=limit, offset=offset
    )


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(body: PatientCreate, db: DbSession, user: OpsUser) -> PatientOut:
    return PatientOut.model_validate(service.create_patient(db, body, user))


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: uuid.UUID, db: DbSession, _user: CurrentUser) -> PatientOut:
    return PatientOut.model_validate(service.get_patient(db, patient_id))


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: uuid.UUID, body: PatientUpdate, db: DbSession, user: OpsUser
) -> PatientOut:
    return PatientOut.model_validate(service.update_patient(db, patient_id, body, user))
