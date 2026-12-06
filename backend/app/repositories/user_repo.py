"""User repository supporting per-request DB verification and token_version revocation."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User


class UserRepository:
    """Data-access methods for application users and the system optimizer actor."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, user_id: int) -> User | None:
        """Fetch a user by primary key."""
        return self._db.get(User, user_id)

    def get_by_username(self, username: str) -> User | None:
        """Fetch a user by exact username using a parameterised query."""
        stmt = select(User).where(User.username == username)
        return self._db.execute(stmt).scalar_one_or_none()

    def get_system_actor(self) -> User | None:
        """Fetch the dedicated inactive system_optimizer requester account."""
        stmt = select(User).where(User.username == "system_optimizer", User.role == "system")
        return self._db.execute(stmt).scalar_one_or_none()

    def bump_token_version(self, user: User) -> int:
        """Increment token_version to revoke all previously issued JWTs for this user."""
        user.token_version += 1
        self._db.flush()
        return user.token_version
