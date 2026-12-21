"""Session rows. Lookups require an unexpired session and an active user."""

from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.persistence.accounts.audit import record_audit


def create_session(
    pool: ConnectionPool, *, token_hash: str, user_id: UUID, expires_at: datetime
) -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
            (token_hash, user_id, expires_at),
        )
        record_audit(conn, action="login", actor_id=user_id, target_id=user_id)


def get_session_user(pool: ConnectionPool, token_hash: str) -> tuple[Any, ...] | None:
    """Return the active user for an unexpired session, or None."""
    with pool.connection() as conn:
        return conn.execute(
            "SELECT u.id, u.username, u.password_hash, u.role, u.may_upload, u.active, u.created_at"
            " FROM sessions s JOIN users u ON u.id = s.user_id"
            " WHERE s.token_hash = %s AND s.expires_at > now() AND u.active",
            (token_hash,),
        ).fetchone()


def delete_session(pool: ConnectionPool, token_hash: str) -> None:
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM sessions WHERE token_hash = %s RETURNING user_id",
            (token_hash,),
        ).fetchone()
        if row is not None:
            record_audit(conn, action="logout", actor_id=row[0], target_id=row[0])


def delete_user_sessions(pool: ConnectionPool, user_id: UUID) -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))


def delete_user_sessions_in(conn: Any, user_id: UUID) -> None:
    conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
