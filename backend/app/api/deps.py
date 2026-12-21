"""Request dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from psycopg_pool import ConnectionPool

from app.config import Settings
from app.identity import User, current_user
from app.persistence.index import index_matches

CurrentUser = Annotated[User, Depends(current_user)]


def require_director(user: CurrentUser) -> User:
    """Admin routes need a signed-in director."""
    if user.role != "director":
        raise HTTPException(403, "Director role required.")
    return user


DirectorUser = Annotated[User, Depends(require_director)]


def pool_of(request: Request) -> ConnectionPool:
    return request.app.state.pool


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


# checked on every request, not at startup, so a reindex run while the API is up takes
# effect at once; it is one single-row read
def index_ready(request: Request) -> bool:
    settings = settings_of(request)
    return index_matches(pool_of(request), settings.embedding_model)
