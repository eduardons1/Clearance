"""Leak suite (constitution Principle I; spec US2): no path returns or feeds the model content
from a document the caller's groups cannot read.

Each scenario checks the API response and, where a model is involved, every prompt the fake
model received. A failure here is a security bug: the build must not pass.
"""

import json
from collections.abc import Callable
from typing import Any

import psycopg
from fastapi.testclient import TestClient
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool
from test_ingest import upload

from app.config import Settings
from app.db import _configure
from app.retrieval import HYBRID_QUERY, retrieve
from conftest import FakeLLM, fake_embedding

ClientFor = Callable[[str], TestClient]

SALARY_BANDS = b"""# Salary Bands

## Senior Engineers

Senior engineers earn between 120000 and 150000 EUR. Code SALARY-SECRET-7731.
"""
SALARY_SECRET = "SALARY-SECRET-7731"
SALARY_QUESTION = "What are the salary bands for senior engineers?"

VACATION = b"""# Vacation Policy

## Eligibility

New employees get 20 vacation days per year. Code VACATION-TEXT-4410.

## Contractors

Contractors do not receive paid vacation days.
"""
VACATION_TEXT = "VACATION-TEXT-4410"

ANALYST = ["user:analyst", "group:all-employees", "group:finance"]


def ask(client: TestClient, question: str, conversation_id: str | None = None) -> Any:
    return client.post("/api/chat", json={"question": question, "conversation_id": conversation_id})


def events(response: Any) -> dict[str, dict[str, Any]]:
    """The SSE stream as {event: data}; token events are dropped."""
    out = {}
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        out[fields["event"]] = json.loads(fields["data"])
    return out


def model_input(llm: FakeLLM) -> str:
    """Everything the model received so far, both calls, system and user parts."""
    return "\n".join(system + "\n" + user for _, system, user in llm.prompts)


def chunk_ids(settings: Settings, document_id: str) -> list[str]:
    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT id FROM chunks WHERE document_id = %s ORDER BY ordinal", (document_id,)
        ).fetchall()
    return [str(row[0]) for row in rows]


def upload_salary_bands(client_for: ClientFor) -> str:
    response = upload(client_for("director"), "salary-bands.md", SALARY_BANDS, "text/markdown")
    assert response.status_code == 201
    return response.json()["id"]


# (1)
def test_analyst_gets_no_hr_passage_in_model_input_or_citations(
    client_for: ClientFor, fake_llm: FakeLLM
):
    upload_salary_bands(client_for)
    fake_llm.answer = "Senior engineers earn a lot [1]."

    done = events(ask(client_for("analyst"), SALARY_QUESTION))["done"]

    assert SALARY_SECRET not in model_input(fake_llm)
    assert all(c["document_title"] != "salary-bands" for c in done["citations"])
    assert SALARY_SECRET not in done["content"]


# (2)
def test_hr_manager_gets_a_salary_bands_citation(client_for: ClientFor, fake_llm: FakeLLM):
    upload_salary_bands(client_for)
    fake_llm.answer = "Senior engineers earn 120000 to 150000 EUR [1]."

    done = events(ask(client_for("hr"), SALARY_QUESTION))["done"]

    assert done["not_found"] is False
    assert [c["document_title"] for c in done["citations"]] == ["salary-bands"]
    assert SALARY_SECRET in model_input(fake_llm)


# (3)
def test_document_without_principals_is_never_retrieved_even_for_director(
    client_for: ClientFor, fake_llm: FakeLLM, settings: Settings
):
    director = client_for("director")
    document_id = upload_salary_bands(client_for)
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("UPDATE documents SET allowed_principals = '{}' WHERE id = %s", (document_id,))
        conn.execute(
            "UPDATE chunks SET allowed_principals = '{}' WHERE document_id = %s", (document_id,)
        )
    fake_llm.answer = "Senior engineers earn a lot [1]."

    done = events(ask(director, SALARY_QUESTION))["done"]

    assert SALARY_SECRET not in model_input(fake_llm)
    assert done["citations"] == []
    assert document_id not in director.get("/api/documents").text
    for chunk_id in chunk_ids(settings, document_id):
        assert director.get(f"/api/passages/{chunk_id}").status_code == 404


# (4)
def test_document_list_hides_titles_the_caller_cannot_read(client_for: ClientFor):
    upload_salary_bands(client_for)

    assert "salary-bands" not in client_for("analyst").get("/api/documents").text
    assert "salary-bands" in client_for("hr").get("/api/documents").text


# (5)
def test_unreadable_passage_answers_404(client_for: ClientFor, settings: Settings):
    (chunk_id, *_) = chunk_ids(settings, upload_salary_bands(client_for))

    response = client_for("analyst").get(f"/api/passages/{chunk_id}")

    assert response.status_code == 404
    assert SALARY_SECRET not in response.text
    assert client_for("hr").get(f"/api/passages/{chunk_id}").status_code == 200


# (6)
def test_another_users_conversation_answers_404_for_read_and_chat(
    client_for: ClientFor, fake_llm: FakeLLM
):
    upload_salary_bands(client_for)
    fake_llm.answer = "Senior engineers earn 120000 to 150000 EUR [1]."
    conversation_id = events(ask(client_for("hr"), SALARY_QUESTION))["meta"]["conversation_id"]
    calls_before = len(fake_llm.prompts)
    analyst = client_for("analyst")

    read = analyst.get(f"/api/conversations/{conversation_id}")
    chat = ask(analyst, "And for juniors?", conversation_id)

    assert read.status_code == 404 and chat.status_code == 404
    assert SALARY_SECRET not in read.text + chat.text
    assert len(fake_llm.prompts) == calls_before  # the model was never called


# (7)
def test_after_delete_a_follow_up_feeds_the_model_none_of_its_text(
    client_for: ClientFor, fake_llm: FakeLLM
):
    director = client_for("director")
    document_id = upload(
        director, "vacation.md", VACATION, "text/markdown", groups=["all-employees"]
    ).json()["id"]
    fake_llm.answer = "New employees get 20 days [1]."
    first = events(ask(director, "How many vacation days do new employees get?"))
    assert first["done"]["citations"], "setup: the first answer must cite the document"
    assert director.delete(f"/api/documents/{document_id}").status_code == 204
    calls_before = len(fake_llm.prompts)

    fake_llm.rewrite = "How many vacation days do contractors get?"
    follow_up = ask(director, "And for contractors?", first["meta"]["conversation_id"])

    later = FakeLLM(prompts=fake_llm.prompts[calls_before:])
    assert VACATION_TEXT not in model_input(later)
    assert "Contractors do not receive" not in model_input(later)
    assert events(follow_up)["done"]["citations"] == []


# (8)
def test_citation_outside_the_retrieved_set_is_removed(client_for: ClientFor, fake_llm: FakeLLM):
    upload_salary_bands(client_for)
    fake_llm.answer = "Senior engineers earn 120000 to 150000 EUR [1]. Also bonuses [7]."

    done = events(ask(client_for("hr"), SALARY_QUESTION))["done"]

    assert [c["marker"] for c in done["citations"]] == [1]
    assert "[7]" not in done["content"]


# (9)
def test_selective_filter_still_returns_the_allowed_passages(
    fake_llm: FakeLLM, settings: Settings, app: TestClient
):
    """Hundreds of closer passages the caller cannot read sit in front of the two it can.
    HNSW returns ef_search (40) candidates; without iterative scans all of them would be
    filtered out and the allowed passages lost."""
    question = "quarterly revenue forecast"
    hidden = [(f"board note {i}", f"{question} board {i}") for i in range(400)]
    add_document(settings, "hidden", "group:leadership", hidden)
    add_document(
        settings,
        "visible",
        "group:finance",
        [
            ("finance part one", f"{question} finance a b c"),
            ("finance part two", f"{question} finance d e f"),
        ],
    )

    def configure(conn: psycopg.Connection) -> None:
        _configure(conn)  # the app's session settings, iterative scan included
        # tiny test tables would otherwise be read sequentially; production-size tables
        # take the HNSW path, which is the one at risk
        conn.execute("SET enable_seqscan = off")
        conn.execute("SET enable_bitmapscan = off")
        conn.commit()

    pool: ConnectionPool = ConnectionPool(
        settings.database_url, min_size=1, max_size=1, configure=configure
    )
    with pool:
        with pool.connection() as conn:
            plan = conn.execute(
                f"EXPLAIN {HYBRID_QUERY}",
                {
                    "principals": ANALYST,
                    "query_vector": Vector(fake_embedding(question)),
                    "question": question,
                    "top_k": 8,
                },
            ).fetchall()
        assert "chunks_embedding_idx" in str(plan), "the test must exercise the HNSW path"

        passages = retrieve(pool, ANALYST, question, settings.retrieval_min_similarity)

    assert sorted(p.text for p in passages) == ["finance part one", "finance part two"]


def add_document(
    settings: Settings, title: str, principal: str, chunks: list[tuple[str, str]]
) -> None:
    """A ready document whose chunks have the given (text, text-to-embed) pairs."""
    with psycopg.connect(settings.database_url) as conn:
        register_vector(conn)
        (document_id,) = conn.execute(
            "INSERT INTO documents (source, source_id, title, mime_type, content_hash,"
            " allowed_principals, status, uploaded_by)"
            " VALUES ('upload', %s, %s, 'text/markdown', %s, %s, 'ready', 'director')"
            " RETURNING id",
            (title, title, title, [principal]),
        ).fetchone()  # type: ignore[misc]
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO chunks (document_id, ordinal, text, embedding, allowed_principals)"
                " VALUES (%s, %s, %s, %s, %s)",
                [
                    (document_id, i, text, Vector(fake_embedding(embed)), [principal])
                    for i, (text, embed) in enumerate(chunks)
                ],
            )


# (10)
def test_reupload_of_an_unreadable_file_confirms_nothing_about_it(client_for: ClientFor):
    upload_salary_bands(client_for)
    analyst = client_for("analyst")

    response = upload(analyst, "my-copy.md", SALARY_BANDS, "text/markdown", ["finance"])

    # the 409 tells the caller a restricted copy exists (accepted: they hold the bytes);
    # it must name no title, id or groups, and must not grant access to the stored copy
    assert response.status_code == 409
    assert response.json() == {"detail": "This file cannot be uploaded."}
    assert analyst.get("/api/documents").json() == []


# (11)
def test_reopened_answer_is_hidden_once_its_source_is_no_longer_readable(
    client_for: ClientFor, fake_llm: FakeLLM, settings: Settings
):
    document_id = upload_salary_bands(client_for)
    fake_llm.answer = f"Senior engineers earn 120000 to 150000 EUR, see {SALARY_SECRET} [1]."
    hr = client_for("hr")
    conversation_id = events(ask(hr, SALARY_QUESTION))["meta"]["conversation_id"]
    # access is revoked outside the app (no API changes a document's groups)
    with psycopg.connect(settings.database_url) as conn:
        for table, key in (("documents", "id"), ("chunks", "document_id")):
            conn.execute(
                f"UPDATE {table} SET allowed_principals = '{{group:leadership}}'"  # type: ignore[arg-type]
                f" WHERE {key} = %s",
                (document_id,),
            )

    response = hr.get(f"/api/conversations/{conversation_id}")

    assert SALARY_SECRET not in response.text
    question, answer = response.json()["messages"]
    assert question["content"] == SALARY_QUESTION
    assert answer["content"] == "This answer cited a source you can no longer access."
    assert [c["state"] for c in answer["citations"]] == ["access_removed"]


# (12)
def test_leaving_a_group_ends_access_on_the_next_question(
    client_for: ClientFor, fake_llm: FakeLLM
):
    upload_salary_bands(client_for)
    fake_llm.answer = f"Senior engineers earn 120000 to 150000 EUR, see {SALARY_SECRET} [1]."
    hr = client_for("hr")
    first = events(ask(hr, SALARY_QUESTION))
    assert first["done"]["citations"], "setup: hr must read the document before leaving"
    calls_before = len(fake_llm.prompts)

    changed = client_for("director").put(
        f"/api/admin/users/{hr.get('/api/me').json()['id']}/access",
        json={"groups": [], "may_upload": True},
    )

    assert changed.status_code == 200
    again = ask(hr, SALARY_QUESTION)
    assert events(again)["done"]["not_found"] is True
    assert SALARY_SECRET not in again.text
    assert len(fake_llm.prompts) == calls_before  # the model was never called
    assert hr.get("/api/documents").json() == []
    reopened = hr.get(f"/api/conversations/{first['meta']['conversation_id']}")
    assert SALARY_SECRET not in reopened.text
