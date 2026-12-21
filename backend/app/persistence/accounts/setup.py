"""Setup-code rows and first-director activation."""

from datetime import datetime
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.persistence.accounts.audit import record_audit
from app.persistence.accounts.users import insert_user

_CONSUME_CODE = (
    "DELETE FROM setup_codes WHERE code_hash = %s AND expires_at > now()"
    " RETURNING code_hash"
)


def replace_setup_code(pool: ConnectionPool, code_hash: str, expires_at: datetime) -> None:
    """Keep a single outstanding setup code. The previous hash is discarded."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM setup_codes")
        conn.execute(
            "INSERT INTO setup_codes (code_hash, expires_at) VALUES (%s, %s)",
            (code_hash, expires_at),
        )
        record_audit(conn, action="setup_code_issued")


def consume_setup_code(pool: ConnectionPool, code_hash: str) -> bool:
    """Delete a matching unexpired setup code. Returns whether a row was removed."""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(_CONSUME_CODE, (code_hash,)).fetchone()
        if row is None:
            return False
        record_audit(conn, action="setup_code_consumed")
    return True


def activate_setup(
    pool: ConnectionPool,
    *,
    code_hash: str,
    username: str,
    password_hash: str,
) -> UUID | None:
    """Create the first director if the setup code is valid and no active director exists."""
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute(
            "SELECT 1 FROM users WHERE role = 'director' AND active AND password_hash IS NOT NULL"
            " LIMIT 1"
        ).fetchone()
        if existing is not None:
            return None
        consumed = conn.execute(_CONSUME_CODE, (code_hash,)).fetchone()
        if consumed is None:
            return None
        user_id = insert_user(
            conn,
            username=username,
            password_hash=password_hash,
            role="director",
            may_upload=True,
            group_keys=[],
        )
        record_audit(
            conn,
            action="setup_activated",
            actor_id=user_id,
            target_id=user_id,
            detail={"username": username},
        )
    return user_id
