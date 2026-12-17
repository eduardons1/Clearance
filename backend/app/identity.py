"""Who is asking, and which principals they hold.

shortcut(M2): identity comes from the X-Demo-User header, trusted as is; config.py refuses to
start this mode unless DEMO_MODE=true. M2 replaces it with validated OIDC tokens, and
principals() keeps the same output, so the permission filter does not change.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, HTTPException


@dataclass(frozen=True)
class DemoUser:
    id: str
    name: str
    groups: tuple[str, ...]


DEMO_USERS: dict[str, DemoUser] = {
    user.id: user
    for user in (
        DemoUser("analyst", "Analyst", ("all-employees", "finance")),
        DemoUser("hr", "HR Manager", ("all-employees", "hr")),
        DemoUser(
            "director",
            "Director",
            ("all-employees", "hr", "finance", "engineering", "leadership"),
        ),
    )
}


def principals(user: DemoUser) -> list[str]:
    """The strings matched against allowed_principals: user:<id> plus group:<g> per group."""
    return [f"user:{user.id}", *(f"group:{group}" for group in user.groups)]


def current_user(x_demo_user: Annotated[str | None, Header()] = None) -> DemoUser:
    """FastAPI dependency: the demo user named by X-Demo-User, or 401."""
    user = DEMO_USERS.get(x_demo_user or "")
    if user is None:
        raise HTTPException(status_code=401, detail="Missing or unknown X-Demo-User header.")
    return user
