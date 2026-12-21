"""Group rows and membership. all-employees is always included."""

from typing import Any
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.persistence.accounts.audit import record_audit

ALL_EMPLOYEES = "all-employees"


def normalize_keys(group_keys: list[str]) -> list[str]:
    keys = [ALL_EMPLOYEES, *[key for key in group_keys if key != ALL_EMPLOYEES]]
    return list(dict.fromkeys(keys))


def add_memberships(conn: Any, user_id: UUID, group_keys: list[str]) -> None:
    for key in normalize_keys(group_keys):
        conn.execute(
            "INSERT INTO user_groups (user_id, group_key) VALUES (%s, %s)",
            (user_id, key),
        )


def list_group_keys(pool: ConnectionPool, user_id: UUID) -> list[str]:
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT group_key FROM user_groups WHERE user_id = %s ORDER BY group_key",
            (user_id,),
        ).fetchall()
    return [key for (key,) in rows]


def list_groups(pool: ConnectionPool) -> list[tuple[Any, ...]]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT key, name, created_at FROM account_groups ORDER BY key"
        ).fetchall()


def create_group(pool: ConnectionPool, *, key: str, name: str, actor_id: UUID) -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "INSERT INTO account_groups (key, name) VALUES (%s, %s)",
            (key, name),
        )
        record_audit(
            conn,
            action="group_created",
            actor_id=actor_id,
            detail={"key": key, "name": name},
        )


def set_user_groups(
    pool: ConnectionPool, *, user_id: UUID, group_keys: list[str], actor_id: UUID
) -> None:
    keys = normalize_keys(group_keys)
    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM user_groups WHERE user_id = %s", (user_id,))
        add_memberships(conn, user_id, keys)
        record_audit(
            conn,
            action="user_groups_changed",
            actor_id=actor_id,
            target_id=user_id,
            detail={"groups": keys},
        )
