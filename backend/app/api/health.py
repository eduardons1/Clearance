"""Health and demo identity endpoints."""

from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, index_ready
from app.identity import DEMO_USERS, DemoUser
from app.schemas import Health

router = APIRouter()


@router.get("/api/health")
def health(request: Request) -> Health:
    return Health(status="ok", index_ready=index_ready(request))


@router.get("/api/demo-users")
def demo_users() -> list[DemoUser]:
    return list(DEMO_USERS.values())


@router.get("/api/me")
def me(user: CurrentUser) -> DemoUser:
    return user
