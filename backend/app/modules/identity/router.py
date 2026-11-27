from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.deps import AdminUser, CurrentUser, DbSession
from app.core.ratelimit import limiter
from app.core.security import create_access_token
from app.modules.identity import service
from app.modules.identity.schemas import LoginRequest, TokenResponse, UserCreate, UserOut

auth_router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])


@auth_router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: DbSession) -> TokenResponse:
    settings = get_settings()
    if settings.rate_limit_enabled:
        # Per email: slows password guessing against one account. Per-IP limits belong at the
        # edge - behind the Next.js BFF every login arrives from the BFF's address.
        limiter("login", settings.login_attempts_per_minute).hit(body.email.lower())
    user = service.authenticate(db, body.email, body.password)
    if user is None:
        # Same message for unknown email and wrong password: no enumeration.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid email or password")
    token = create_access_token(str(user.id), user.role.value, settings)
    return TokenResponse(
        access_token=token,
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


@auth_router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@users_router.get("", response_model=list[UserOut])
def list_users(db: DbSession, _admin: AdminUser) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in service.list_users(db)]


@users_router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: DbSession, admin: AdminUser) -> UserOut:
    return UserOut.model_validate(service.create_user(db, body, actor=admin))
