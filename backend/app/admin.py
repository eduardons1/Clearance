"""Technician commands for first setup, director recovery, and demo documents.
The technician has no app account.

Run in compose:
  docker compose exec api python -m app.admin setup
  docker compose exec api python -m app.admin reset-key <username>
  docker compose exec api python -m app.admin seed-demo

The one-time code or key is printed here, not written to the API logs.
"""

import argparse

from app.accounts.invites import issue_setup_code, reset_invite_key_for_username
from app.config import load_settings
from app.db import migrate, open_pool
from app.seed import seed


def setup() -> None:
    settings = load_settings()
    migrate(settings.database_url)
    with open_pool(settings.database_url) as pool:
        try:
            code = issue_setup_code(pool)
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
    print("Give this one-time setup code to the director. It is shown only once:")
    print(code)


def reset_key(username: str) -> None:
    settings = load_settings()
    migrate(settings.database_url)
    with open_pool(settings.database_url) as pool:
        try:
            key = reset_invite_key_for_username(pool, username=username, actor_id=None)
        except ValueError as error:
            raise SystemExit(str(error)) from error
    print("Give this one-time key to the account holder. It is shown only once:")
    print(key)


def seed_demo() -> None:
    settings = load_settings()
    migrate(settings.database_url)
    with open_pool(settings.database_url) as pool:
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT id FROM users"
                " WHERE role = 'director' AND active AND password_hash IS NOT NULL"
                " ORDER BY created_at LIMIT 1"
            ).fetchone()
        if row is None:
            raise SystemExit("No active director. Run `python -m app.admin setup` first.")
        try:
            loaded = seed(pool, settings.embedding_model, str(row[0]))
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
    print(
        f"Loaded {loaded} demo documents and added the director to the demo groups."
        " Invite the demo users from /admin."
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("setup", help="issue a one-time code for the first director")
    reset = sub.add_parser("reset-key", help="issue a new invite key for an existing account")
    reset.add_argument("username")
    sub.add_parser("seed-demo", help="load demo-data into an empty database")
    args = parser.parse_args(argv)
    if args.command == "setup":
        setup()
        return
    if args.command == "reset-key":
        reset_key(args.username)
        return
    if args.command == "seed-demo":
        seed_demo()
        return
    parser.error(f"unknown command: {args.command}")


if __name__ == "__main__":
    main()
