"""Invite rows. Creating or replacing a key also writes the pending account when needed."""

from datetime import datetime
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.persistence.accounts.audit import record_audit
from app.persistence.accounts.groups import normalize_keys
from app.persistence.accounts.sessions import delete_user_sessions_in
from app.persistence.accounts.users import insert_user, set_password_hash


def ingest_invited_user(
    pool: ConnectionPool,
    *,
    username: str,
    role: str,
    may_upload: bool,
    group_keys: list[str],
    key_hash: str,
    expires_at: datetime,
    actor_id: UUID,
) -> UUID:
    """Create a pending account and its invite in one transaction."""
    with pool.connection() as conn, conn.transaction():
        user_id = insert_user(
            conn,
            username=username,
            password_hash=None,
            role=role,
            may_upload=may_upload,
            group_keys=group_keys,
        )
        conn.execute(
            "INSERT INTO invites (user_id, key_hash, expires_at) VALUES (%s, %s, %s)",
            (user_id, key_hash, expires_at),
        )
        record_audit(
            conn,
            action="user_invited",
            actor_id=actor_id,
            target_id=user_id,
            detail={"username": username, "role": role, "groups": normalize_keys(group_keys)},
        )
    return user_id


def replace_invite(
    pool: ConnectionPool,
    *,
    user_id: UUID,
    key_hash: str,
    expires_at: datetime,
    actor_id: UUID | None,
) -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM invites WHERE user_id = %s", (user_id,))
        conn.execute(
            "INSERT INTO invites (user_id, key_hash, expires_at) VALUES (%s, %s, %s)",
            (user_id, key_hash, expires_at),
        )
        conn.execute("UPDATE users SET password_hash = NULL WHERE id = %s", (user_id,))
        delete_user_sessions_in(conn, user_id)
        record_audit(conn, action="invite_replaced", actor_id=actor_id, target_id=user_id)


def cancel_invite(pool: ConnectionPool, *, user_id: UUID, actor_id: UUID) -> bool:
    """Delete an outstanding invite. Returns whether a row was removed."""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM invites WHERE user_id = %s RETURNING user_id",
            (user_id,),
        ).fetchone()
        if row is None:
            return False
        record_audit(conn, action="invite_cancelled", actor_id=actor_id, target_id=user_id)
    return True


def activate_invite(
    pool: ConnectionPool,
    *,
    username: str,
    key_hash: str,
    password_hash: str,
) -> UUID | None:
    """Set the password and delete the invite. Returns None for a bad, used, or expired key."""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT u.id FROM users u JOIN invites i ON i.user_id = u.id"
            " WHERE lower(u.username) = lower(%s) AND i.key_hash = %s"
            " AND i.expires_at > now() AND u.active"
            " FOR UPDATE OF u, i",
            (username, key_hash),
        ).fetchone()
        if row is None:
            return None
        user_id: UUID = row[0]
        conn.execute("DELETE FROM invites WHERE user_id = %s", (user_id,))
        set_password_hash(conn, user_id, password_hash)
        delete_user_sessions_in(conn, user_id)
        record_audit(conn, action="invite_activated", actor_id=user_id, target_id=user_id)
    return user_id
