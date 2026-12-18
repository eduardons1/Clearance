"""Passage reads. The requested chunk is filtered by the caller's principals."""

from typing import Any
from uuid import UUID

from psycopg_pool import ConnectionPool


def get_readable(
    pool: ConnectionPool, passage_id: UUID, principals: list[str]
) -> tuple[Any, ...] | None:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT c.id, c.document_id, d.title, c.heading_path, c.page, c.text,"
            " (SELECT text FROM chunks WHERE document_id = c.document_id"
            "  AND ordinal = c.ordinal - 1),"
            " (SELECT text FROM chunks WHERE document_id = c.document_id"
            "  AND ordinal = c.ordinal + 1)"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE c.id = %s AND c.allowed_principals && %s",
            (passage_id, principals),
        ).fetchone()
