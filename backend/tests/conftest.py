"""Shared fixtures: a real Postgres (never mocked), the app, fake providers, per-user clients.

Only the three provider functions are replaced (research R12); every query runs for real.
"""

import hashlib
import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import psycopg
import pytest
from fastapi.testclient import TestClient
from testcontainers.community.postgres import PostgresContainer

from app import providers
from app.config import Settings, load_settings
from app.main import create_app

EMBEDDING_DIM = 1024


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("pgvector/pgvector:pg17", driver=None) as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def settings(database_url: str) -> Settings:
    return load_settings({"DATABASE_URL": database_url, "DEMO_MODE": "true"})


def fake_embedding(text: str) -> list[float]:
    """Bag of hashed words, normalized: deterministic, and texts sharing words are close,
    so similarity-based behavior can be tested without a model."""
    vector = [0.0] * EMBEDDING_DIM
    for word in re.findall(r"\w+", text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIM] += 1.0
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:  # cosine distance is undefined for a zero vector
        vector[0], norm = 1.0, 1.0
    return [x / norm for x in vector]


@dataclass
class FakeLLM:
    """Scripted model output. Tests set `answer` / `rewrite` and inspect `prompts`."""

    answer: str = "No answer scripted."
    rewrite: str = "No rewrite scripted."
    prompts: list[tuple[str, str, str]] = field(default_factory=list)  # (call, system, user)

    def stream_answer(self, system: str, user: str) -> Iterator[str]:
        self.prompts.append(("stream_answer", system, user))
        # several fragments, like a real stream
        yield from re.findall(r"\S+\s*", self.answer)

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(("complete", system, user))
        return self.rewrite


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    llm = FakeLLM()
    monkeypatch.setattr(providers, "embed", lambda texts: [fake_embedding(t) for t in texts])
    monkeypatch.setattr(providers, "stream_answer", llm.stream_answer)
    monkeypatch.setattr(providers, "complete", llm.complete)
    return llm


def _empty_database(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT tablename FROM pg_tables"
            " WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
        ).fetchall()
        if tables:
            names = ", ".join(f'"{name}"' for (name,) in tables)
            conn.execute(f"TRUNCATE {names} CASCADE".encode())


@pytest.fixture
def app(settings: Settings, fake_llm: FakeLLM) -> Iterator[TestClient]:
    """The started app (migrations applied), with an empty database for each test.
    Yields an anonymous client; use `client_for` to act as a demo user."""
    with TestClient(create_app(settings)) as client:
        yield client
    _empty_database(settings.database_url)


@pytest.fixture
def client_for(app: TestClient) -> Callable[[str], TestClient]:
    """client_for("hr") -> a client sending X-Demo-User: hr on every request."""

    def make(user_id: str) -> TestClient:
        # Not entered as a context manager: the app fixture already ran startup,
        # and app.state is shared by every client of the same app.
        return TestClient(app.app, headers={"X-Demo-User": user_id})

    return make
