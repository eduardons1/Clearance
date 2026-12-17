"""Hybrid retrieval under the permission filter (DESIGN.md §6, research R2, R9).

One SQL query: the `allowed` CTE keeps only chunks whose allowed_principals overlap the
caller's principals, and both rankings (vector, full-text) read from it, so no ranking can
see a chunk the caller may not read. The two rankings are fused with Reciprocal Rank Fusion.
"""

from dataclasses import dataclass

from pgvector import Vector
from psycopg_pool import ConnectionPool

from app import providers

TOP_K = 8

HYBRID_QUERY = """
WITH allowed AS NOT MATERIALIZED (
    SELECT id, embedding, tsv FROM chunks WHERE allowed_principals && %(principals)s
),
vec AS (
    SELECT id,
           1 - (embedding <=> %(query_vector)s) AS similarity,
           row_number() OVER (ORDER BY embedding <=> %(query_vector)s) AS r
    FROM allowed
    ORDER BY embedding <=> %(query_vector)s
    LIMIT 50
),
-- any word may match: websearch_to_tsquery joins words with AND, and with the 'simple'
-- configuration a natural question ("What does CT-2024-0193 cover?") would then match
-- only passages containing every word of it
q AS (
    SELECT replace(websearch_to_tsquery('simple', %(question)s)::text, '&', '|')::tsquery
           AS query
),
fts AS (
    SELECT allowed.id, row_number() OVER (ORDER BY ts_rank_cd(tsv, q.query) DESC) AS r
    FROM allowed, q
    WHERE tsv @@ q.query
    ORDER BY ts_rank_cd(tsv, q.query) DESC
    LIMIT 50
),
fused AS (
    SELECT id, sum(1.0 / (60 + r)) AS score
    FROM (SELECT id, r FROM vec UNION ALL SELECT id, r FROM fts) ranked
    GROUP BY id
)
SELECT c.id::text, c.document_id::text, d.title, c.heading_path, c.page, c.text,
       (SELECT max(similarity) FROM vec) AS top_similarity
FROM fused
JOIN chunks c ON c.id = fused.id
JOIN documents d ON d.id = c.document_id
ORDER BY fused.score DESC, c.id
LIMIT %(top_k)s
"""


@dataclass(frozen=True)
class Passage:
    id: str
    document_id: str
    document_title: str
    heading_path: str
    page: int | None
    text: str


def retrieve(
    pool: ConnectionPool, principals: list[str], question: str, min_similarity: float
) -> list[Passage]:
    """The best passages the caller may read, or [] when nothing is close enough."""
    (query_vector,) = providers.embed([question])
    with pool.connection() as conn:
        rows = conn.execute(
            HYBRID_QUERY,
            {
                "principals": principals,
                "query_vector": Vector(query_vector),
                "question": question,
                "top_k": TOP_K,
            },
        ).fetchall()
    # shortcut(M1): gate on the best cosine similarity, uncalibrated; M1 gates on a
    # calibrated reranker score. RRF scores are rank-based and cannot express "nothing fits".
    if not rows or rows[0][6] < min_similarity:
        return []
    return [Passage(*row[:6]) for row in rows]
