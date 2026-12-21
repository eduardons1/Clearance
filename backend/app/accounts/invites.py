"""Issue setup codes and invite keys, and activate the accounts that use them."""

from datetime import UTC, datetime
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.accounts.passwords import hash_password
from app.accounts.tokens import INVITE_TTL, SETUP_TTL, generate_key, hash_secret
from app.persistence.accounts import invites as invite_store
from app.persistence.accounts import setup as setup_store
from app.persistence.accounts import users as user_store


def issue_setup_code(pool: ConnectionPool) -> str:
    """Return a one-time setup code. Refuses when an active director already exists."""
    if user_store.active_director_exists(pool):
        raise RuntimeError("An active director already exists.")
    code = generate_key()
    expires_at = datetime.now(UTC) + SETUP_TTL
    setup_store.replace_setup_code(pool, hash_secret(code), expires_at)
    return code


def invite_user(
    pool: ConnectionPool,
    *,
    username: str,
    role: str,
    may_upload: bool,
    group_keys: list[str],
    actor_id: UUID,
) -> tuple[UUID, str]:
    """Create a pending account and return (user_id, invite key). The key is not stored."""
    username = username.strip()
    if not username:
        raise ValueError("Username is required.")
    if role not in {"director", "employee"}:
        raise ValueError("Role must be director or employee.")
    key = generate_key()
    user_id = invite_store.ingest_invited_user(
        pool,
        username=username,
        role=role,
        may_upload=may_upload,
        group_keys=group_keys,
        key_hash=hash_secret(key),
        expires_at=datetime.now(UTC) + INVITE_TTL,
        actor_id=actor_id,
    )
    return user_id, key


def reset_invite_key(
    pool: ConnectionPool, *, user_id: UUID, actor_id: UUID | None
) -> str:
    """Replace the invite key and end existing sessions. Returns the new key once."""
    user = user_store.get_user_by_id(pool, user_id)
    if user is None:
        raise ValueError("Unknown user.")
    key = generate_key()
    invite_store.replace_invite(
        pool,
        user_id=user_id,
        key_hash=hash_secret(key),
        expires_at=datetime.now(UTC) + INVITE_TTL,
        actor_id=actor_id,
    )
    return key


def reset_invite_key_for_username(
    pool: ConnectionPool, *, username: str, actor_id: UUID | None
) -> str:
    """Look up the account by username, then issue a new invite key."""
    user = user_store.get_user_by_username(pool, username.strip())
    if user is None:
        raise ValueError("Unknown user.")
    return reset_invite_key(pool, user_id=user[0], actor_id=actor_id)


def cancel_invite(pool: ConnectionPool, *, user_id: UUID, actor_id: UUID) -> None:
    """Drop the outstanding key so it can no longer activate the account."""
    user = user_store.get_user_by_id(pool, user_id)
    if user is None:
        raise ValueError("Unknown user.")
    if not invite_store.cancel_invite(pool, user_id=user_id, actor_id=actor_id):
        raise ValueError("No outstanding invite.")


def activate_first_director(
    pool: ConnectionPool, *, code: str, username: str, password: str
) -> UUID:
    """Turn a valid setup code into the first director account."""
    username = username.strip()
    if not username:
        raise ValueError("Username is required.")
    user_id = setup_store.activate_setup(
        pool,
        code_hash=hash_secret(code),
        username=username,
        password_hash=hash_password(password),
    )
    if user_id is None:
        raise ValueError("Invalid or expired setup code.")
    return user_id


def activate_invited_user(
    pool: ConnectionPool, *, username: str, key: str, password: str
) -> UUID:
    """Set the password for a pending invite. The same error covers every failed key."""
    user_id = invite_store.activate_invite(
        pool,
        username=username.strip(),
        key_hash=hash_secret(key),
        password_hash=hash_password(password),
    )
    if user_id is None:
        raise ValueError("Invalid or expired invite key.")
    return user_id
