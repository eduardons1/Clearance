"""FastAPI app: startup (guards, migrations, index check) and routes.

Run with `uvicorn app.main:create_app --factory`, so configuration is checked when the server
starts: a bad setting stops it with one clear message instead of a startup traceback.

Every query that returns documents filters on `allowed_principals && <caller's principals>`;
a document the caller cannot read answers 404, never 403, so its existence stays hidden.
"""

import hashlib
import json
import logging
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import PurePath
from typing import Annotated, Any
from uuid import UUID, uuid4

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
from fastapi.responses import StreamingResponse
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from app import providers
from app.answer import NOT_FOUND, Citation, answer_prompt, standalone_question, verify_answer
from app.config import Settings, load_settings
from app.db import migrate, open_pool
from app.identity import DEMO_USERS, DemoUser, current_user, principals
from app.ingest import SUPPORTED_TYPES, ingest
from app.retrieval import retrieve
from app.seed import seed

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ACCESS_REMOVED_ANSWER = "This answer cited a source you can no longer access."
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


class PassageDetail(BaseModel):
    id: UUID
    document_id: UUID
    document_title: str
    heading_path: str
    page: int | None
    text: str
    before: str | None  # text of the neighbouring passages in the same document
    after: str | None


class Message(BaseModel):
    id: UUID
    role: str
    content: str
    citations: list[Citation]
    not_found: bool
    created_at: datetime


class Conversation(BaseModel):
    id: UUID
    messages: list[Message]


class ChatRequest(BaseModel):
    conversation_id: UUID | None = None
    question: str = Field(min_length=1, max_length=2000)


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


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
            if settings.seed_demo_data:
                # in a thread, so the API answers while the documents are embedded; they
                # show as "processing" until then. shortcut(M3): like upload ingestion, a
                # restart mid-seed leaves documents "processing"; the M3 job queue retries
                threading.Thread(
                    target=seed, args=(pool, settings.embedding_model), daemon=True
                ).start()
            yield

    app = FastAPI(title="Clearance", lifespan=lifespan)

    def pool_of(request: Request) -> ConnectionPool:
        return request.app.state.pool

    # checked on every request, not at startup, so a reindex run while the API is up takes
    # effect at once; it is one single-row read
    def index_ready(request: Request) -> bool:
        return index_matches(pool_of(request), settings.embedding_model)

    @app.get("/api/health")
    def health(request: Request) -> Health:
        return Health(status="ok", index_ready=index_ready(request))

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

    @app.get("/api/passages/{passage_id}")
    def get_passage(request: Request, user: CurrentUser, passage_id: UUID) -> PassageDetail:
        with pool_of(request).connection() as conn:
            row = conn.execute(
                "SELECT c.id, c.document_id, d.title, c.heading_path, c.page, c.text,"
                " (SELECT text FROM chunks WHERE document_id = c.document_id"
                "  AND ordinal = c.ordinal - 1),"
                " (SELECT text FROM chunks WHERE document_id = c.document_id"
                "  AND ordinal = c.ordinal + 1)"
                " FROM chunks c JOIN documents d ON d.id = c.document_id"
                " WHERE c.id = %s AND c.allowed_principals && %s",
                (passage_id, principals(user)),
            ).fetchone()
        if row is None:  # missing and not readable look the same
            raise HTTPException(404, "Passage not found.")
        keys = PassageDetail.model_fields
        return PassageDetail(**dict(zip(keys, row, strict=True)))

    @app.get("/api/conversations/{conversation_id}")
    def get_conversation(
        request: Request, user: CurrentUser, conversation_id: UUID
    ) -> Conversation:
        with pool_of(request).connection() as conn:
            owned = conn.execute(
                "SELECT 1 FROM conversations WHERE id = %s AND owner = %s",
                (conversation_id, user.id),
            ).fetchone()
            if owned is None:
                raise HTTPException(404, "Conversation not found.")
            rows = conn.execute(
                "SELECT id, role, content, citations, not_found, created_at FROM messages"
                " WHERE conversation_id = %s ORDER BY created_at",
                (conversation_id,),
            ).fetchall()
            cited = [c["chunk_id"] for row in rows for c in row[3] or []]
            # readability is decided in SQL with the caller's current principals, so a
            # revoked group turns old citations into "access_removed" (Principle I)
            chunks = {
                str(chunk_id): rest
                for chunk_id, *rest in conn.execute(
                    "SELECT c.id, d.title, c.heading_path, c.page,"
                    " c.allowed_principals && %s"
                    " FROM chunks c JOIN documents d ON d.id = c.document_id"
                    " WHERE c.id = ANY(%s::uuid[])",
                    (principals(user), cited),
                )
            }

        def resolve(stored: dict[str, Any]) -> Citation:
            chunk = chunks.get(stored["chunk_id"])
            if chunk is None or not chunk[3]:
                # no title or heading: they would reveal what the caller can no longer read
                state = "document_removed" if chunk is None else "access_removed"
                return Citation(
                    marker=stored["marker"],
                    passage_id=stored["chunk_id"],
                    document_title="",
                    heading_path="",
                    page=None,
                    state=state,
                )
            title, heading_path, page, _ = chunk
            return Citation(
                marker=stored["marker"],
                passage_id=stored["chunk_id"],
                document_title=title,
                heading_path=heading_path,
                page=page,
            )

        def message(id_: UUID, role: str, content: str, stored: Any, not_found: bool, at: Any):
            resolved = [resolve(c) for c in stored or []]
            if any(c.state == "access_removed" for c in resolved):
                # the stored answer quotes a source the caller can no longer read
                content = ACCESS_REMOVED_ANSWER
            return Message(
                id=id_,
                role=role,
                content=content,
                citations=resolved,
                not_found=bool(not_found),
                created_at=at,
            )

        return Conversation(
            id=conversation_id,
            messages=[message(*row) for row in rows],
        )

    @app.post("/api/chat", response_class=StreamingResponse)
    def chat(request: Request, user: CurrentUser, body: ChatRequest) -> StreamingResponse:
        if not index_ready(request):
            raise HTTPException(
                409,
                "The configured embedding model differs from the indexed one."
                " Run `python -m app.reindex` before asking questions.",
            )
        pool = pool_of(request)
        with pool.connection() as conn, conn.transaction():
            if body.conversation_id is None:
                (conversation_id,) = conn.execute(  # type: ignore[misc]
                    "INSERT INTO conversations (owner) VALUES (%s) RETURNING id", (user.id,)
                ).fetchone()
            else:
                conversation_id = body.conversation_id
                owned = conn.execute(
                    "SELECT 1 FROM conversations WHERE id = %s AND owner = %s",
                    (conversation_id, user.id),
                ).fetchone()
                if owned is None:
                    raise HTTPException(404, "Conversation not found.")
            history = conn.execute(
                "SELECT role, content FROM messages WHERE conversation_id = %s ORDER BY created_at",
                (conversation_id,),
            ).fetchall()
            conn.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', %s)",
                (conversation_id, body.question),
            )
        message_id = uuid4()

        def save_answer(
            question: str, content: str, citations: list[dict[str, Any]], not_found: bool
        ) -> None:
            with pool.connection() as conn:
                conn.execute(
                    "INSERT INTO messages (id, conversation_id, role, content,"
                    " standalone_question, citations, not_found)"
                    " VALUES (%s, %s, 'assistant', %s, %s, %s, %s)",
                    (message_id, conversation_id, content, question, Jsonb(citations), not_found),
                )

        def events() -> Iterator[str]:
            yield sse(
                "meta", {"conversation_id": str(conversation_id), "message_id": str(message_id)}
            )
            try:
                # retrieval runs again on every turn with the user's current principals;
                # nothing from earlier answers is reused (constitution, Principle I)
                question = standalone_question(history, body.question)  # type: ignore[arg-type]
                passages = retrieve(
                    pool, principals(user), question, settings.retrieval_min_similarity
                )
                if not passages:  # the gate: no model call (R2)
                    save_answer(question, NOT_FOUND, [], True)
                    yield sse("done", {"content": NOT_FOUND, "citations": [], "not_found": True})
                    return
                streamed = []
                for text in providers.stream_answer(*answer_prompt(question, passages)):
                    streamed.append(text)
                    yield sse("token", {"text": text})
                result = verify_answer("".join(streamed), passages)
            except Exception as error:
                # details only in the log: provider errors can echo keys or URLs
                log.exception("Chat failed for conversation %s", conversation_id)
                if isinstance(error, providers.ProviderError):
                    message = (
                        "The model provider could not be reached or rejected the request."
                        " Check the model provider settings."
                    )
                else:
                    message = "The answer could not be generated."
                # no assistant message is stored: the question can simply be asked again
                yield sse("error", {"message": message})
                return
            save_answer(
                question,
                result.content,
                [{"marker": c.marker, "chunk_id": c.passage_id} for c in result.citations],
                result.not_found,
            )
            citations = [c.model_dump() for c in result.citations]
            yield sse(
                "done",
                {"content": result.content, "citations": citations, "not_found": result.not_found},
            )

        return StreamingResponse(events(), media_type="text/event-stream")

    return app
