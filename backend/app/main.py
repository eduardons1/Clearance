"""FastAPI app: startup (guards, migrations, index check) and routes.

Run with `uvicorn app.main:create_app --factory`, so configuration is checked when the server
starts: a bad setting stops it with one clear message instead of a startup traceback.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from app.config import Settings, load_settings
from app.db import migrate, open_pool
from app.identity import DEMO_USERS, DemoUser, current_user


class Health(BaseModel):
    status: str
    index_ready: bool


def index_matches(pool: ConnectionPool, embedding_model: str) -> bool:
    """False when passages were embedded with another model than the configured one (FR-016).
    An empty index has no model yet, so it matches."""
    with pool.connection() as conn:
        row = conn.execute("SELECT embedding_model FROM index_meta").fetchone()
    return row is None or row[0] == embedding_model


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()  # exits with a clear message on bad config

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        migrate(settings.database_url)
        with open_pool(settings.database_url) as pool:
            app.state.settings = settings
            app.state.pool = pool
            app.state.index_ready = index_matches(pool, settings.embedding_model)
            yield

    app = FastAPI(title="Clearance", lifespan=lifespan)

    @app.get("/api/health")
    def health(request: Request) -> Health:
        return Health(status="ok", index_ready=request.app.state.index_ready)

    @app.get("/api/demo-users")
    def demo_users() -> list[DemoUser]:
        return list(DEMO_USERS.values())

    @app.get("/api/me")
    def me(user: Annotated[DemoUser, Depends(current_user)]) -> DemoUser:
        return user

    return app
