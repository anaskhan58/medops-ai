from fastapi import APIRouter

from app.core.deps import CurrentUser, DbSession
from app.modules.analytics import service
from app.modules.analytics.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["analytics"])


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(db: DbSession, _user: CurrentUser) -> DashboardSummary:
    """Aggregate counts only - no patient-identifying data - so every role may read it."""
    return service.dashboard_summary(db)
