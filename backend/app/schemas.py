"""HTTP request and response models. Citation is shared with answer verification."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.answer import Citation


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
