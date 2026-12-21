"""Failed-login rows. The username key is stored in lowercase, including unknown names."""

from datetime import timedelta

from psycopg_pool import ConnectionPool

# The first four failures have no wait. From the fifth, the wait doubles and stops at 15 minutes.
_FREE_FAILURES = 4
_MAX_WAIT_MINUTES = 15


def _username_key(username: str) -> str:
    return username.strip().lower()


def _wait_after(failures: int) -> timedelta | None:
    if failures <= _FREE_FAILURES:
        return None
    minutes = min(_MAX_WAIT_MINUTES, 2 ** (failures - 5))
    return timedelta(minutes=minutes)


def login_is_delayed(pool: ConnectionPool, username: str) -> bool:
    """True while next_allowed_at is still in the future."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM login_attempts"
            " WHERE username = %s AND next_allowed_at IS NOT NULL AND next_allowed_at > now()",
            (_username_key(username),),
        ).fetchone()
    return row is not None


def record_login_failure(pool: ConnectionPool, username: str) -> None:
    """Increment the failure count and, from the fifth failure, set the next allowed time."""
    key = _username_key(username)
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "INSERT INTO login_attempts (username, failures, updated_at)"
            " VALUES (%s, 1, now())"
            " ON CONFLICT (username) DO UPDATE"
            " SET failures = login_attempts.failures + 1, updated_at = now()"
            " RETURNING failures",
            (key,),
        ).fetchone()
        if row is None:
            raise RuntimeError("login_attempts upsert returned no row")
        wait = _wait_after(int(row[0]))
        if wait is None:
            conn.execute(
                "UPDATE login_attempts SET next_allowed_at = NULL WHERE username = %s",
                (key,),
            )
        else:
            conn.execute(
                "UPDATE login_attempts SET next_allowed_at = now() + %s WHERE username = %s",
                (wait, key),
            )


def clear_login_attempts(pool: ConnectionPool, username: str) -> None:
    """Drop the row after a successful sign-in."""
    with pool.connection() as conn:
        conn.execute(
            "DELETE FROM login_attempts WHERE username = %s",
            (_username_key(username),),
        )
