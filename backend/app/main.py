"""FastAPI app: startup (guards, migrations, index check) and router registration.

Run with `uvicorn app.main:create_app --factory`, so configuration is checked when the server
starts: a bad setting stops it with one clear message instead of a startup traceback.

Every query that returns documents filters on `allowed_principals && <caller's principals>`;
a document the caller cannot read answers 404, never 403, so its existence stays hidden.
"""

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import chat, conversations, documents, health, passages
from app.config import Settings, load_settings
from app.db import migrate, open_pool
from app.seed import seed


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()  # exits with a clear message on bad config

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        migrate(settings.database_url)
        with open_pool(settings.database_url) as pool:
            app.state.settings = settings
            app.state.pool = pool
            if settings.seed_demo_data:
                # in a thread, so the API answers while the documents are embedded; they
                # show as "processing" until then. shortcut(M3): like upload ingestion, a
                # restart mid-seed leaves documents "processing"; the M3 job queue retries
                threading.Thread(
                    target=seed, args=(pool, settings.embedding_model), daemon=True
                ).start()
            yield

    app = FastAPI(title="Clearance", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(passages.router)
    app.include_router(conversations.router)
    app.include_router(chat.router)
    return app
