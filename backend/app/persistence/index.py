"""Whether the stored vectors match the configured embedding model."""

from psycopg_pool import ConnectionPool


def index_matches(pool: ConnectionPool, embedding_model: str) -> bool:
    """False when passages were embedded with another model than the configured one (FR-016).
    An empty index has no model yet, so it matches."""
    with pool.connection() as conn:
        row = conn.execute("SELECT embedding_model FROM index_meta").fetchone()
    return row is None or row[0] == embedding_model
