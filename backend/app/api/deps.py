"""Request dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends, Request
from psycopg_pool import ConnectionPool

from app.config import Settings
from app.identity import DemoUser, current_user
from app.persistence.index import index_matches

CurrentUser = Annotated[DemoUser, Depends(current_user)]


def pool_of(request: Request) -> ConnectionPool:
    return request.app.state.pool


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


# checked on every request, not at startup, so a reindex run while the API is up takes
# effect at once; it is one single-row read
def index_ready(request: Request) -> bool:
    settings = settings_of(request)
    return index_matches(pool_of(request), settings.embedding_model)
