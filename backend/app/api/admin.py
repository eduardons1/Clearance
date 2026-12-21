"""Director routes for invites, groups, and account state. Every route checks the role."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
from pydantic import BaseModel, Field

from app.accounts.invites import cancel_invite, invite_user, reset_invite_key
from app.api.deps import DirectorUser, pool_of
from app.persistence.accounts import groups as group_store
from app.persistence.accounts import users as user_store

router = APIRouter()


class InviteRequest(BaseModel):
    username: str = Field(min_length=1)
    role: str = "employee"
    may_upload: bool = False
    groups: list[str] = Field(default_factory=list)


class InviteCreated(BaseModel):
    id: UUID
    username: str
    key: str


class ResetKeyResponse(BaseModel):
    key: str


class GroupsRequest(BaseModel):
    groups: list[str]


class GroupCreateRequest(BaseModel):
    key: str = Field(min_length=1)
    name: str = Field(min_length=1)


class AdminUser(BaseModel):
    id: UUID
    username: str
    role: str
    may_upload: bool
    active: bool
    pending: bool
    groups: list[str]


class AdminGroup(BaseModel):
    key: str
    name: str


def _actor(user: DirectorUser) -> UUID:
    return UUID(user.id)


def _admin_user(pool, row: tuple) -> AdminUser:
    user_id: UUID = row[0]
    return AdminUser(
        id=user_id,
        username=row[1],
        role=row[3],
        may_upload=row[4],
        active=row[5],
        pending=row[2] is None,
        groups=group_store.list_group_keys(pool, user_id),
    )


def _user_or_404(pool, user_id: UUID) -> tuple:
    row = user_store.get_user_by_id(pool, user_id)
    if row is None:
        raise HTTPException(404, "User not found.")
    return row


@router.get("/api/admin/users")
def list_users(request: Request, user: DirectorUser) -> list[AdminUser]:
    pool = pool_of(request)
    return [_admin_user(pool, row) for row in user_store.list_users(pool)]


@router.post("/api/admin/users", status_code=201)
def invite(request: Request, user: DirectorUser, body: InviteRequest) -> InviteCreated:
    pool = pool_of(request)
    try:
        user_id, key = invite_user(
            pool,
            username=body.username,
            role=body.role,
            may_upload=body.may_upload,
            group_keys=body.groups,
            actor_id=_actor(user),
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except UniqueViolation as error:
        raise HTTPException(409, "That username is already taken.") from error
    except ForeignKeyViolation as error:
        raise HTTPException(400, "Unknown group.") from error
    return InviteCreated(id=user_id, username=body.username.strip(), key=key)


@router.post("/api/admin/users/{user_id}/reset-key")
def reset_key(request: Request, user: DirectorUser, user_id: UUID) -> ResetKeyResponse:
    pool = pool_of(request)
    _user_or_404(pool, user_id)
    try:
        key = reset_invite_key(pool, user_id=user_id, actor_id=_actor(user))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return ResetKeyResponse(key=key)


@router.delete("/api/admin/users/{user_id}/invite", status_code=204)
def cancel_user_invite(request: Request, user: DirectorUser, user_id: UUID) -> None:
    try:
        cancel_invite(pool_of(request), user_id=user_id, actor_id=_actor(user))
    except ValueError as error:
        status = 404 if str(error) == "Unknown user." else 400
        raise HTTPException(status, str(error)) from error


@router.put("/api/admin/users/{user_id}/groups")
def set_groups(
    request: Request, user: DirectorUser, user_id: UUID, body: GroupsRequest
) -> AdminUser:
    pool = pool_of(request)
    _user_or_404(pool, user_id)
    try:
        group_store.set_user_groups(
            pool, user_id=user_id, group_keys=body.groups, actor_id=_actor(user)
        )
    except ForeignKeyViolation as error:
        raise HTTPException(400, "Unknown group.") from error
    return _admin_user(pool, user_store.get_user_by_id(pool, user_id))  # type: ignore[arg-type]


@router.post("/api/admin/users/{user_id}/deactivate")
def deactivate(request: Request, user: DirectorUser, user_id: UUID) -> AdminUser:
    pool = pool_of(request)
    row = _user_or_404(pool, user_id)
    if row[3] == "director" and row[2] is not None and row[5]:
        if user_store.count_active_directors(pool) <= 1:
            raise HTTPException(400, "The last active director cannot be deactivated.")
    user_store.set_user_active(pool, user_id=user_id, active=False, actor_id=_actor(user))
    return _admin_user(pool, user_store.get_user_by_id(pool, user_id))  # type: ignore[arg-type]


@router.post("/api/admin/users/{user_id}/activate")
def activate(request: Request, user: DirectorUser, user_id: UUID) -> AdminUser:
    pool = pool_of(request)
    _user_or_404(pool, user_id)
    user_store.set_user_active(pool, user_id=user_id, active=True, actor_id=_actor(user))
    return _admin_user(pool, user_store.get_user_by_id(pool, user_id))  # type: ignore[arg-type]


@router.get("/api/admin/groups")
def list_groups(request: Request, user: DirectorUser) -> list[AdminGroup]:
    rows = group_store.list_groups(pool_of(request))
    return [AdminGroup(key=key, name=name) for key, name, _created in rows]


@router.post("/api/admin/groups", status_code=201)
def create_group(
    request: Request, user: DirectorUser, body: GroupCreateRequest
) -> AdminGroup:
    try:
        group_store.create_group(
            pool_of(request),
            key=body.key.strip(),
            name=body.name.strip(),
            actor_id=_actor(user),
        )
    except UniqueViolation as error:
        raise HTTPException(409, "That group already exists.") from error
    except CheckViolation as error:
        raise HTTPException(400, "Group key must be lowercase words joined by hyphens.") from error
    return AdminGroup(key=body.key.strip(), name=body.name.strip())
