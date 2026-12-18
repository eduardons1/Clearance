"""Conversation and message rows. Ownership is checked in SQL; citation readability too."""

from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool


def load_owned(
    pool: ConnectionPool, conversation_id: UUID, owner: str, principals: list[str]
) -> tuple[list[tuple[Any, ...]], dict[str, list[Any]]] | None:
    """Messages and cited-chunk readability for a conversation the caller owns.

    Returns None when the conversation is missing or belongs to someone else.
    Each cited chunk maps to [title, heading_path, page, readable].
    """
    with pool.connection() as conn:
        owned = conn.execute(
            "SELECT 1 FROM conversations WHERE id = %s AND owner = %s",
            (conversation_id, owner),
        ).fetchone()
        if owned is None:
            return None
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
                (principals, cited),
            )
        }
    return rows, chunks


def begin_turn(
    pool: ConnectionPool,
    owner: str,
    conversation_id: UUID | None,
    question: str,
) -> tuple[UUID, list[tuple[Any, ...]]] | None:
    """Create or resume a conversation, load history, and store the new user question.

    Returns None when conversation_id is set but the caller does not own it.
    History is the messages before this question, as (role, content) pairs.
    """
    with pool.connection() as conn, conn.transaction():
        if conversation_id is None:
            created = conn.execute(
                "INSERT INTO conversations (owner) VALUES (%s) RETURNING id", (owner,)
            ).fetchone()
            assert created is not None
            turn_id: UUID = created[0]
        else:
            owned = conn.execute(
                "SELECT 1 FROM conversations WHERE id = %s AND owner = %s",
                (conversation_id, owner),
            ).fetchone()
            if owned is None:
                return None
            turn_id = conversation_id
        history = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = %s ORDER BY created_at",
            (turn_id,),
        ).fetchall()
        conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', %s)",
            (turn_id, question),
        )
    return turn_id, history


def save_assistant_message(
    pool: ConnectionPool,
    *,
    message_id: UUID,
    conversation_id: UUID,
    content: str,
    standalone_question: str,
    citations: list[dict[str, Any]],
    not_found: bool,
) -> None:
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content,"
            " standalone_question, citations, not_found)"
            " VALUES (%s, %s, 'assistant', %s, %s, %s, %s)",
            (
                message_id,
                conversation_id,
                content,
                standalone_question,
                Jsonb(citations),
                not_found,
            ),
        )
