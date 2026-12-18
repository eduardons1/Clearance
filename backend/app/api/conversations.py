"""Read a conversation the caller owns, re-checking citation access."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app.answer import Citation
from app.api.deps import CurrentUser, pool_of
from app.identity import principals
from app.persistence.conversations import load_owned
from app.schemas import Conversation, Message

router = APIRouter()

ACCESS_REMOVED_ANSWER = "This answer cited a source you can no longer access."


@router.get("/api/conversations/{conversation_id}")
def get_conversation(request: Request, user: CurrentUser, conversation_id: UUID) -> Conversation:
    loaded = load_owned(pool_of(request), conversation_id, user.id, principals(user))
    if loaded is None:
        raise HTTPException(404, "Conversation not found.")
    rows, chunks = loaded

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
