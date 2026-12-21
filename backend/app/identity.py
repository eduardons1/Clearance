"""Who is asking, and which principals they hold.

Identity comes from the session cookie. principals() is what the SQL permission filter
matches against allowed_principals.
"""

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request

from app.accounts.sessions import user_for_session
from app.persistence.accounts.groups import list_group_keys

SESSION_COOKIE = "clearance_session"


@dataclass(frozen=True)
class User:
    id: str
    name: str
    groups: tuple[str, ...]
    role: str
    may_upload: bool


def principals(user: User) -> list[str]:
    """The strings matched against allowed_principals: user:<id> plus group:<g> per group."""
    return [f"user:{user.id}", *(f"group:{group}" for group in user.groups)]


def current_user(request: Request) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    token = request.cookies.get(SESSION_COOKIE, "")
    row = user_for_session(request.app.state.pool, token)
    if row is None:
        raise HTTPException(status_code=401, detail="Not signed in.")
    user_id: UUID = row[0]
    groups = tuple(list_group_keys(request.app.state.pool, user_id))
    return User(
        id=str(user_id),
        name=row[1],
        groups=groups,
        role=row[3],
        may_upload=row[4],
    )
