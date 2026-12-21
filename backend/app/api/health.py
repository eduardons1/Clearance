"""Health and the current signed-in user."""

from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, index_ready
from app.identity import User
from app.schemas import Health

router = APIRouter()


@router.get("/api/health")
def health(request: Request) -> Health:
    return Health(status="ok", index_ready=index_ready(request))


@router.get("/api/me")
def me(user: CurrentUser) -> User:
    return user
