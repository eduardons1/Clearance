"""FastAPI app: startup (guards, migrations, index check) and routes.

Run with `uvicorn app.main:create_app --factory`, so configuration is checked when the server
starts: a bad setting stops it with one clear message instead of a startup traceback.

Every query that returns documents filters on `allowed_principals && <caller's principals>`;
a document the caller cannot read answers 404, never 403, so its existence stays hidden.
"""

import hashlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import PurePath
from typing import Annotated, Any
from uuid import UUID

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from app.config import Settings, load_settings
from app.db import migrate, open_pool
from app.identity import DEMO_USERS, DemoUser, current_user, principals
from app.ingest import SUPPORTED_TYPES, ingest

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
DOCUMENT_COLUMNS = (
    "id, title, mime_type, status, error, allowed_principals, uploaded_by, created_at"
)

CurrentUser = Annotated[DemoUser, Depends(current_user)]


class Health(BaseModel):
    status: str
    index_ready: bool


class Document(BaseModel):
    id: UUID
    title: str
    mime_type: str
    status: str
    error: str | None
    groups: list[str]  # group names only; user principals are not exposed
    uploaded_by: str
    created_at: datetime
    duplicate: bool | None = None

    @classmethod
    def from_row(cls, row: tuple[Any, ...], duplicate: bool | None = None) -> "Document":
        id_, title, mime_type, status, error, allowed, uploaded_by, created_at = row
        groups = [p.removeprefix("group:") for p in allowed if p.startswith("group:")]
        return cls(
            id=id_,
            title=title,
            mime_type=mime_type,
            status=status,
            error=error,
            groups=groups,
            uploaded_by=uploaded_by,
            created_at=created_at,
            duplicate=duplicate,
        )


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

    def pool_of(request: Request) -> ConnectionPool:
        return request.app.state.pool

    @app.get("/api/health")
    def health(request: Request) -> Health:
        return Health(status="ok", index_ready=request.app.state.index_ready)

    @app.get("/api/demo-users")
    def demo_users() -> list[DemoUser]:
        return list(DEMO_USERS.values())

    @app.get("/api/me")
    def me(user: CurrentUser) -> DemoUser:
        return user

    # The body cap bounds what a client can make the server read; the 50 MB file rule is
    # checked exactly below (the body also carries multipart overhead).
    @app.post("/api/documents", status_code=201, max_body_size=MAX_UPLOAD_BYTES + 1024 * 1024)
    def upload_document(
        request: Request,
        response: Response,
        background: BackgroundTasks,
        user: CurrentUser,
        file: UploadFile,
        groups: Annotated[list[str], Form(default_factory=list)],
    ) -> Document:
        mime_type = SUPPORTED_TYPES.get(PurePath(file.filename or "").suffix.lower())
        if mime_type is None:
            supported = ", ".join(SUPPORTED_TYPES)
            raise HTTPException(415, f"Unsupported file type. Supported types: {supported}.")
        content = file.file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "The file is larger than 50 MB.")
        if not groups:
            raise HTTPException(400, "Choose at least one group that may read this document.")
        not_held = sorted(set(groups) - set(user.groups))
        if not_held:
            raise HTTPException(400, f"You are not a member of: {', '.join(not_held)}.")

        digest = hashlib.sha256(content).hexdigest()
        allowed = [f"group:{group}" for group in dict.fromkeys(groups)]
        pool = pool_of(request)
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "INSERT INTO documents (source, source_id, title, mime_type, content_hash,"
                " allowed_principals, uploaded_by) VALUES ('upload', %s, %s, %s, %s, %s, %s)"
                f" ON CONFLICT (source, source_id) DO NOTHING RETURNING {DOCUMENT_COLUMNS}",
                (digest, PurePath(file.filename or "").stem, mime_type, digest, allowed, user.id),
            ).fetchone()
            if row is None:  # identical bytes already stored (FR-017)
                existing = conn.execute(
                    f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE source = 'upload'"
                    " AND source_id = %s AND allowed_principals && %s",
                    (digest, principals(user)),
                ).fetchone()
                if existing is None:
                    # stored under groups the caller cannot read: confirm nothing about it
                    raise HTTPException(409, "This file cannot be uploaded.")
                response.status_code = 200
                return Document.from_row(existing, duplicate=True)
            conn.execute("INSERT INTO document_blobs VALUES (%s, %s)", (row[0], content))

        background.add_task(ingest, pool, row[0], settings.embedding_model)
        return Document.from_row(row)

    @app.get("/api/documents")
    def list_documents(request: Request, user: CurrentUser) -> list[Document]:
        with pool_of(request).connection() as conn:
            rows = conn.execute(
                f"SELECT {DOCUMENT_COLUMNS} FROM documents"
                " WHERE allowed_principals && %s ORDER BY created_at DESC",
                (principals(user),),
            ).fetchall()
        return [Document.from_row(row) for row in rows]

    @app.delete("/api/documents/{document_id}", status_code=204)
    def delete_document(request: Request, user: CurrentUser, document_id: UUID) -> None:
        with pool_of(request).connection() as conn:
            row = conn.execute(
                "SELECT uploaded_by FROM documents WHERE id = %s AND allowed_principals && %s",
                (document_id, principals(user)),
            ).fetchone()
            if row is None:
                raise HTTPException(404, "Document not found.")
            if row[0] != user.id:
                raise HTTPException(403, "Only the uploader can delete this document.")
            # blob and passages go with it (ON DELETE CASCADE)
            conn.execute("DELETE FROM documents WHERE id = %s", (document_id,))

    return app
