"""User rows. Reads return the stored password hash; callers never log it."""

from typing import Any, Literal
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.persistence.accounts.audit import record_audit
from app.persistence.accounts.groups import add_memberships, normalize_keys

USER_COLUMNS = "id, username, password_hash, role, may_upload, active, created_at"


def insert_user(
    conn: Any,
    *,
    username: str,
    password_hash: str | None,
    role: str,
    may_upload: bool,
    group_keys: list[str],
) -> UUID:
    (user_id,) = conn.execute(
        "INSERT INTO users (username, password_hash, role, may_upload)"
        " VALUES (%s, %s, %s, %s) RETURNING id",
        (username, password_hash, role, may_upload),
    ).fetchone()
    add_memberships(conn, user_id, group_keys)
    return user_id


def active_director_exists(pool: ConnectionPool) -> bool:
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE role = 'director' AND active AND password_hash IS NOT NULL"
            " LIMIT 1"
        ).fetchone()
    return row is not None


def get_user_by_id(pool: ConnectionPool, user_id: UUID) -> tuple[Any, ...] | None:
    with pool.connection() as conn:
        return conn.execute(
            f"SELECT {USER_COLUMNS} FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()


def get_user_by_username(pool: ConnectionPool, username: str) -> tuple[Any, ...] | None:
    with pool.connection() as conn:
        return conn.execute(
            f"SELECT {USER_COLUMNS} FROM users WHERE lower(username) = lower(%s)",
            (username,),
        ).fetchone()


def list_users(pool: ConnectionPool) -> list[tuple[Any, ...]]:
    with pool.connection() as conn:
        return conn.execute(
            f"SELECT {USER_COLUMNS} FROM users ORDER BY lower(username)"
        ).fetchall()


def set_password_hash(conn: Any, user_id: UUID, password_hash: str) -> None:
    conn.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s",
        (password_hash, user_id),
    )


def set_access(
    pool: ConnectionPool,
    *,
    user_id: UUID,
    group_keys: list[str],
    may_upload: bool,
    actor_id: UUID,
) -> None:
    """Replace what the account may read and whether it may upload, in one transaction."""
    keys = normalize_keys(group_keys)
    with pool.connection() as conn, conn.transaction():
        # locks the row, so two saves for the same account cannot mix their groups
        conn.execute("UPDATE users SET may_upload = %s WHERE id = %s", (may_upload, user_id))
        conn.execute("DELETE FROM user_groups WHERE user_id = %s", (user_id,))
        add_memberships(conn, user_id, keys)
        record_audit(
            conn,
            action="user_access_changed",
            actor_id=actor_id,
            target_id=user_id,
            detail={"groups": keys, "may_upload": may_upload},
        )


def activate_user(pool: ConnectionPool, *, user_id: UUID, actor_id: UUID) -> None:
    """Reactivate an account. Deactivation goes through deactivate_user only."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("UPDATE users SET active = true WHERE id = %s", (user_id,))
        record_audit(
            conn,
            action="user_activated",
            actor_id=actor_id,
            target_id=user_id,
        )


def deactivate_user(
    pool: ConnectionPool, *, user_id: UUID, actor_id: UUID
) -> Literal["ok", "last_director"]:
    """Deactivate the account unless it is the last director who can still sign in."""
    with pool.connection() as conn, conn.transaction():
        directors = conn.execute(
            "SELECT id FROM users"
            " WHERE role = 'director' AND active AND password_hash IS NOT NULL"
            " FOR UPDATE"
        ).fetchall()
        director_ids = {row[0] for row in directors}
        if user_id in director_ids and len(director_ids) == 1:
            return "last_director"
        conn.execute("UPDATE users SET active = false WHERE id = %s", (user_id,))
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM invites WHERE user_id = %s", (user_id,))
        record_audit(
            conn,
            action="user_deactivated",
            actor_id=actor_id,
            target_id=user_id,
        )
    return "ok"
