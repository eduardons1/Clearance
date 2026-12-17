"""Connection pool and migration runner. Postgres is the only stateful dependency."""

from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def migrate(database_url: str) -> list[str]:
    """Apply new migrations in filename order, each in its own transaction.

    Returns the filenames applied in this run.
    """
    applied_now: list[str] = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT filename FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in done:
                continue
            with conn.transaction():
                # bytes, because psycopg types a query read from a file as unsafe str
                conn.execute(path.read_bytes())
                conn.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (path.name,))
            applied_now.append(path.name)
    return applied_now


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    # Under a restrictive permission filter, keep scanning the HNSW index until enough
    # rows pass the filter instead of returning too few candidates (research R9).
    conn.execute("SET hnsw.iterative_scan = relaxed_order")
    conn.commit()


def open_pool(database_url: str) -> ConnectionPool:
    """Open the app's pool. Run migrate() first: registering the vector type needs the
    extension that the first migration creates."""
    return ConnectionPool(database_url, configure=_configure, open=True)
