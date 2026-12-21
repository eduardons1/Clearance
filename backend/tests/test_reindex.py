"""Reindex (FR-016): re-embed stored chunks in place with the configured embedding model."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from pgvector.psycopg import register_vector
from test_ingest import upload
from test_leaks import VACATION, ask, events

from app import providers
from app.config import Settings
from app.main import create_app
from app.reindex import reindex
from conftest import EMBEDDING_DIM, FakeLLM, fake_embedding

NEW_MODEL = "new-embedder"


def new_embedding(text: str) -> list[float]:
    """A different but still deterministic model: the old vector, reversed."""
    return fake_embedding(text)[::-1]


def index_state(database_url: str) -> dict[str, Any]:
    with psycopg.connect(database_url) as conn:
        register_vector(conn)
        chunks = conn.execute("SELECT id, text, embedding FROM chunks ORDER BY id").fetchall()
        meta = conn.execute("SELECT embedding_model, embedding_dim FROM index_meta").fetchone()
        models = conn.execute("SELECT DISTINCT embedding_model FROM documents").fetchall()
    return {
        "chunks": [(str(id_), text, vector.to_list()) for id_, text, vector in chunks],
        "meta": meta,
        "document_models": sorted(model for (model,) in models),
    }


def test_reindex_re_embeds_in_place_and_keeps_citations_valid(
    app: TestClient,
    client_for: Callable[[str], TestClient],
    fake_llm: FakeLLM,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
):
    hr = client_for("hr")
    assert (
        upload(hr, "vacation.md", VACATION, "text/markdown", ["all-employees"]).status_code == 201
    )
    fake_llm.answer = "New employees get 20 days [1]."
    question = "How many vacation days do new employees get?"
    conversation_id = events(ask(hr, question))["meta"]["conversation_id"]
    before = index_state(settings.database_url)

    # the deployment sets a new EMBEDDING_MODEL and restarts the API
    with TestClient(create_app(replace(settings, embedding_model=NEW_MODEL))) as restarted:
        hr = TestClient(restarted.app, base_url="http://localhost")
        hr.cookies.update(client_for("hr").cookies)
        assert hr.get("/api/health").json()["index_ready"] is False
        assert ask(hr, question).status_code == 409

        monkeypatch.setattr(providers, "embed", lambda texts: [new_embedding(t) for t in texts])
        pool = restarted.app.state.pool  # type: ignore[attr-defined]
        assert reindex(pool, NEW_MODEL) == len(before["chunks"])

        after = index_state(settings.database_url)
        # same passages, same ids, new vectors
        assert [(id_, text) for id_, text, _ in after["chunks"]] == [
            (id_, text) for id_, text, _ in before["chunks"]
        ]
        for _, text, vector in after["chunks"]:
            assert vector == pytest.approx(new_embedding(text))
        assert after["meta"] == (NEW_MODEL, EMBEDDING_DIM)
        assert after["document_models"] == [NEW_MODEL]
        # the running API answers again without a second restart
        assert hr.get("/api/health").json()["index_ready"] is True
        assert ask(hr, question).status_code == 200
        # and the answer stored before the reindex still cites a live passage
        (_, answer, *_) = hr.get(f"/api/conversations/{conversation_id}").json()["messages"]
        assert [c["state"] for c in answer["citations"]] == ["ok"]
        assert answer["content"] == "New employees get 20 days [1]."


def test_failed_reindex_writes_nothing(
    app: TestClient,
    client_for: Callable[[str], TestClient],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
):
    hr = client_for("hr")
    assert (
        upload(hr, "vacation.md", VACATION, "text/markdown", ["all-employees"]).status_code == 201
    )
    before = index_state(settings.database_url)

    def unreachable(texts: list[str]) -> list[list[float]]:
        raise providers.ProviderError("APIConnectionError")

    monkeypatch.setattr(providers, "embed", unreachable)
    with pytest.raises(providers.ProviderError):
        reindex(app.app.state.pool, NEW_MODEL)  # type: ignore[attr-defined]

    assert index_state(settings.database_url) == before


def test_reindex_of_an_empty_index_records_no_model(app: TestClient, settings: Settings):
    assert reindex(app.app.state.pool, NEW_MODEL) == 0  # type: ignore[attr-defined]
    assert index_state(settings.database_url)["meta"] is None
