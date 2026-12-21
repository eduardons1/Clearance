"""Generate and hash setup codes, invite keys, and session tokens. Secrets are shown once."""

import hashlib
import secrets
from datetime import timedelta

# 32 characters: no 0, O, 1, or I. Twenty characters carry 100 bits.
KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
KEY_GROUPS = 5
KEY_GROUP_LEN = 4
SETUP_TTL = timedelta(hours=48)
INVITE_TTL = timedelta(hours=48)
SESSION_TTL = timedelta(hours=12)


def normalize_secret(value: str) -> str:
    return value.strip().upper().replace(" ", "")


def hash_secret(value: str) -> str:
    return hashlib.sha256(normalize_secret(value).encode()).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_key() -> str:
    chars = [secrets.choice(KEY_ALPHABET) for _ in range(KEY_GROUPS * KEY_GROUP_LEN)]
    groups = [
        "".join(chars[i : i + KEY_GROUP_LEN])
        for i in range(0, len(chars), KEY_GROUP_LEN)
    ]
    return "-".join(groups)


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)
