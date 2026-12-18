"""Document rows and blobs. Reads filter on allowed_principals && the caller's principals."""

from typing import Any
from uuid import UUID

from psycopg_pool import ConnectionPool

DOCUMENT_COLUMNS = (
    "id, title, mime_type, status, error, allowed_principals, uploaded_by, created_at"
)


def insert_upload(
    pool: ConnectionPool,
    *,
    digest: str,
    title: str,
    mime_type: str,
    allowed: list[str],
    uploaded_by: str,
    content: bytes,
    principals: list[str],
) -> tuple[str, tuple[Any, ...] | None]:
    """Store a new upload, or report a duplicate.

    Returns ("created", row), ("duplicate", existing readable row), or ("conflict", None)
    when identical bytes exist under groups the caller cannot read.
    """
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "INSERT INTO documents (source, source_id, title, mime_type, content_hash,"
            " allowed_principals, uploaded_by) VALUES ('upload', %s, %s, %s, %s, %s, %s)"
            f" ON CONFLICT (source, source_id) DO NOTHING RETURNING {DOCUMENT_COLUMNS}",
            (digest, title, mime_type, digest, allowed, uploaded_by),
        ).fetchone()
        if row is None:  # identical bytes already stored (FR-017)
            existing = conn.execute(
                f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE source = 'upload'"
                " AND source_id = %s AND allowed_principals && %s",
                (digest, principals),
            ).fetchone()
            if existing is None:
                # stored under groups the caller cannot read: confirm nothing about it
                return "conflict", None
            return "duplicate", existing
        conn.execute("INSERT INTO document_blobs VALUES (%s, %s)", (row[0], content))
    return "created", row


def list_readable(pool: ConnectionPool, principals: list[str]) -> list[tuple[Any, ...]]:
    with pool.connection() as conn:
        return conn.execute(
            f"SELECT {DOCUMENT_COLUMNS} FROM documents"
            " WHERE allowed_principals && %s ORDER BY created_at DESC",
            (principals,),
        ).fetchall()


def delete_owned(
    pool: ConnectionPool, document_id: UUID, principals: list[str], user_id: str
) -> str:
    """Delete a document the caller uploaded.

    Returns "deleted", "missing" (absent or unreadable), or "forbidden" (readable, not owner).
    """
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT uploaded_by FROM documents WHERE id = %s AND allowed_principals && %s",
            (document_id, principals),
        ).fetchone()
        if row is None:
            return "missing"
        if row[0] != user_id:
            return "forbidden"
        # blob and passages go with it (ON DELETE CASCADE)
        conn.execute("DELETE FROM documents WHERE id = %s", (document_id,))
    return "deleted"
