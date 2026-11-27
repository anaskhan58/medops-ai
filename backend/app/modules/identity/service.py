from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.events import DomainEvent, event_bus
from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.modules.identity.models import User
from app.modules.identity.schemas import UserCreate


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Return the user if credentials are valid, else None.

    Always runs one bcrypt check so a missing email costs the same time as a
    wrong password (prevents user enumeration by timing).
    """
    user = get_by_email(db, email)
    if user is None:
        verify_password(password, DUMMY_HASH)
        return None
    if not verify_password(password, user.hashed_password) or not user.is_active:
        return None
    return user


def create_user(db: Session, data: UserCreate, actor: User | None) -> User:
    if get_by_email(db, data.email) is not None:
        raise ConflictError("a user with this email already exists")
    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        role=data.role,
    )
    db.add(user)
    db.flush()
    event_bus.publish(
        db,
        DomainEvent(
            name="user.created",
            entity_type="user",
            entity_id=str(user.id),
            actor_id=str(actor.id) if actor else None,
            payload={"role": user.role.value},
        ),
    )
    db.commit()
    return user


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))
