"""Hash and check passwords with Argon2id. Common passwords come from a local file."""

from functools import cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_PASSWORD_HASHER = PasswordHasher()
MIN_PASSWORD_LENGTH = 12
# SecLists Pwdb_top-1000.txt, from the Pwdb-Public corpus.
COMMON_PASSWORDS_PATH = Path(__file__).with_name("common_passwords.txt")
# Used when the username is unknown, so a failed login still pays the Argon2 cost.
DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("dummy-password-not-used")


@cache
def common_passwords() -> frozenset[str]:
    lines = COMMON_PASSWORDS_PATH.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip())


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if password.strip().lower() in common_passwords():
        raise ValueError("This password is too common.")


def hash_password(password: str) -> str:
    validate_password(password)
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
