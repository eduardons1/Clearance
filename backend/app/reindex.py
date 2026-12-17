"""Re-embed every stored passage with the configured embedding model (FR-016).

Run after changing EMBEDDING_MODEL: `python -m app.reindex` (in compose:
`docker compose exec api python -m app.reindex`). Until then the API refuses questions,
because the index holds vectors from another model.

Passages are re-embedded in place: chunking does not depend on the embedding model, so the
chunk ids stay and the citations stored in conversations keep pointing at live passages.
"""

from psycopg_pool import ConnectionPool

from app import providers
from app.config import load_settings
from app.db import migrate, open_pool
from app.ingest import EMBED_BATCH


def reindex(pool: ConnectionPool, embedding_model: str) -> int:
    """Re-embed all chunks in one transaction and record the model; returns the count.
    Any embedding failure raises before anything is written."""
    with pool.connection() as conn:
        chunks = conn.execute("SELECT id, text FROM chunks").fetchall()

    # shortcut(M3): all vectors are held in memory and written at once; the M3 job queue
    # re-embeds in resumable batches
    texts = [text for _, text in chunks]
    vectors = [
        vector
        for start in range(0, len(texts), EMBED_BATCH)
        for vector in providers.embed(texts[start : start + EMBED_BATCH])
    ]

    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM index_meta")
        if not chunks:  # an empty index has no model: the next upload records one
            return 0
        with conn.cursor() as cursor:
            # a chunk replaced by a concurrent upload is simply not found here; its new
            # passages were embedded with the configured model already
            cursor.executemany(
                "UPDATE chunks SET embedding = %s::vector WHERE id = %s",
                [(vector, id_) for (id_, _), vector in zip(chunks, vectors, strict=True)],
            )
        conn.execute(
            "UPDATE documents SET embedding_model = %s WHERE status = 'ready'",
            (embedding_model,),
        )
        conn.execute(
            "INSERT INTO index_meta (embedding_model, embedding_dim) VALUES (%s, %s)",
            (embedding_model, len(vectors[0])),
        )
    return len(chunks)


def main() -> None:
    settings = load_settings()
    migrate(settings.database_url)
    with open_pool(settings.database_url) as pool:
        count = reindex(pool, settings.embedding_model)
    print(f"Re-embedded {count} passages with {settings.embedding_model}.")


if __name__ == "__main__":
    main()
