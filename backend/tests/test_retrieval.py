"""Hybrid retrieval: RRF fusion, the similarity gate, and full-text rescue (research R2, R9).

Chunks get explicit embeddings so vector ranks are fixed; the fake embedder maps the
question to fake_embedding(question).
"""

import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from app.retrieval import retrieve
from conftest import fake_embedding

EVERYONE = ["user:analyst", "group:all-employees"]


@pytest.fixture
def pool(app: TestClient) -> ConnectionPool:
    return app.app.state.pool  # type: ignore[attr-defined]


def add_chunk(pool: ConnectionPool, name: str, text: str, embedding: list[float]) -> None:
    """One document with one chunk, readable by group:all-employees."""
    with pool.connection() as conn:
        (document_id,) = conn.execute(
            "INSERT INTO documents (source, source_id, title, mime_type, content_hash,"
            " allowed_principals, status, uploaded_by)"
            " VALUES ('upload', %s, %s, 'text/markdown', %s, '{group:all-employees}',"
            " 'ready', 'director') RETURNING id",
            (name, name, name),
        ).fetchone()  # type: ignore[misc]
        conn.execute(
            "INSERT INTO chunks (document_id, ordinal, text, embedding, allowed_principals)"
            " VALUES (%s, 0, %s, %s::vector, '{group:all-employees}')",
            (document_id, text, embedding),
        )


def titles(pool: ConnectionPool, question: str, min_similarity: float = 0.45) -> list[str]:
    return [p.document_title for p in retrieve(pool, EVERYONE, question, min_similarity)]


def test_rrf_fuses_vector_and_full_text_ranks(pool: ConnectionPool):
    # question "alpha beta"; vector ranks A > B > C > D, full-text ranks B > C (A, D no match)
    add_chunk(pool, "A", "zzz", fake_embedding("alpha beta"))
    add_chunk(pool, "B", "alpha beta alpha beta", fake_embedding("alpha gamma"))
    add_chunk(pool, "C", "alpha beta", fake_embedding("alpha delta epsilon zeta"))
    add_chunk(pool, "D", "omega", fake_embedding("omega"))

    # B: 1/62 + 1/61, C: 1/63 + 1/62, A: 1/61, D: 1/64
    assert titles(pool, "alpha beta") == ["B", "C", "A", "D"]


def test_at_most_eight_passages(pool: ConnectionPool):
    for i in range(12):
        add_chunk(pool, f"doc-{i}", f"alpha text {i}", fake_embedding(f"alpha {i}"))

    assert len(titles(pool, "alpha")) == 8


def test_gate_returns_nothing_below_min_similarity(pool: ConnectionPool):
    # cosine similarity between "alpha beta" and "alpha gamma" is 0.5
    add_chunk(pool, "half-match", "unrelated words", fake_embedding("alpha gamma"))

    assert titles(pool, "alpha beta", min_similarity=0.45) == ["half-match"]
    assert titles(pool, "alpha beta", min_similarity=0.6) == []


def test_gate_with_no_readable_chunks_returns_nothing(pool: ConnectionPool):
    assert titles(pool, "alpha beta") == []


def test_exact_code_found_through_full_text_when_vectors_disagree(pool: ConnectionPool):
    # a natural question: most of its words are absent from the passage, so full-text
    # matching must not require every word
    question = "What does CT-2024-0193 cover?"
    # eight passages closer to the question by vector, none containing the code
    for i in range(8):
        add_chunk(pool, f"distractor-{i}", f"filler {i}", fake_embedding(f"{question} near {i}"))
    add_chunk(
        pool,
        "contract",
        "Supplier agreement CT-2024-0193 renews in March.",
        fake_embedding("completely different vocabulary"),
    )

    assert titles(pool, question)[0] == "contract"
