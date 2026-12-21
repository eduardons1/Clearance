"""Sign in, read the current session, and sign out."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.accounts.passwords import DUMMY_PASSWORD_HASH, verify_password
from app.accounts.tokens import SESSION_TTL, generate_session_token, hash_token
from app.persistence.accounts import login_attempts as attempt_store
from app.persistence.accounts import sessions as session_store
from app.persistence.accounts import users as user_store

_INVALID_LOGIN = "Invalid username or password."


def login(pool: ConnectionPool, *, username: str, password: str) -> tuple[UUID, str, str]:
    """Return (user_id, username, session token). The token is shown once, in the cookie."""
    username = username.strip()
    if attempt_store.login_is_delayed(pool, username):
        raise ValueError(_INVALID_LOGIN)
    user = user_store.get_user_by_username(pool, username)
    password_hash = user[2] if user is not None and user[2] is not None else DUMMY_PASSWORD_HASH
    password_ok = verify_password(password_hash, password)
    if user is None or user[2] is None or not user[5] or not password_ok:
        attempt_store.record_login_failure(pool, username)
        raise ValueError(_INVALID_LOGIN)
    attempt_store.clear_login_attempts(pool, username)
    return user[0], user[1], start_session(pool, user[0])


def start_session(pool: ConnectionPool, user_id: UUID) -> str:
    """Create a session and return the raw token for the cookie."""
    token = generate_session_token()
    session_store.create_session(
        pool,
        token_hash=hash_token(token),
        user_id=user_id,
        expires_at=datetime.now(UTC) + SESSION_TTL,
    )
    return token


def user_for_session(pool: ConnectionPool, token: str) -> tuple[Any, ...] | None:
    if not token:
        return None
    return session_store.get_session_user(pool, hash_token(token))


def logout(pool: ConnectionPool, token: str) -> None:
    if token:
        session_store.delete_session(pool, hash_token(token))
