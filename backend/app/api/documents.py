"""Upload, list, and delete documents the caller may read."""

import hashlib
from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request, Response, UploadFile

from app.api.deps import CurrentUser, pool_of, settings_of
from app.identity import principals
from app.ingest import SUPPORTED_TYPES, ingest
from app.persistence import documents as document_store
from app.schemas import Document

router = APIRouter()

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


# The body cap bounds what a client can make the server read; the 50 MB file rule is
# checked exactly below (the body also carries multipart overhead).
@router.post("/api/documents", status_code=201, max_body_size=MAX_UPLOAD_BYTES + 1024 * 1024)
def upload_document(
    request: Request,
    response: Response,
    background: BackgroundTasks,
    user: CurrentUser,
    file: UploadFile,
    groups: Annotated[list[str], Form(default_factory=list)],
) -> Document:
    if not user.may_upload:
        raise HTTPException(403, "You cannot upload documents.")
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
    outcome, row = document_store.insert_upload(
        pool,
        digest=digest,
        title=PurePath(file.filename or "").stem,
        mime_type=mime_type,
        allowed=allowed,
        uploaded_by=user.id,
        content=content,
        principals=principals(user),
    )
    if outcome == "conflict" or row is None:
        raise HTTPException(409, "This file cannot be uploaded.")
    if outcome == "duplicate":
        response.status_code = 200
        return Document.from_row(row, duplicate=True)
    background.add_task(ingest, pool, row[0], settings_of(request).embedding_model)
    return Document.from_row(row)


@router.get("/api/documents")
def list_documents(request: Request, user: CurrentUser) -> list[Document]:
    rows = document_store.list_readable(pool_of(request), principals(user))
    return [Document.from_row(row) for row in rows]


@router.delete("/api/documents/{document_id}", status_code=204)
def delete_document(request: Request, user: CurrentUser, document_id: UUID) -> None:
    outcome = document_store.delete_owned(pool_of(request), document_id, principals(user), user.id)
    if outcome == "missing":
        raise HTTPException(404, "Document not found.")
    if outcome == "forbidden":
        raise HTTPException(403, "Only the uploader can delete this document.")
