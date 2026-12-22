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
from app.accounts.invites import issue_setup_code
from app.config import Settings, load_settings
from app.main import create_app

EMBEDDING_DIM = 1024
DIRECTOR_PASSWORD = "correct-horse-battery"
DIRECTOR_USERNAME = "director"
EMPLOYEE_PASSWORD = "employee-password"

# Same groups the leak tests used with the old demo identities.
COMPANY_GROUPS = (
    ("hr", "HR"),
    ("finance", "Finance"),
    ("engineering", "Engineering"),
    ("leadership", "Leadership"),
)
COMPANY_PEOPLE = {
    "director": {
        "role": "director",
        "may_upload": True,
        "groups": ["hr", "finance", "engineering", "leadership"],
        "password": DIRECTOR_PASSWORD,
    },
    "analyst": {
        "role": "employee",
        "may_upload": True,
        "groups": ["finance"],
        "password": EMPLOYEE_PASSWORD,
    },
    "hr": {
        "role": "employee",
        "may_upload": True,
        "groups": ["hr"],
        "password": EMPLOYEE_PASSWORD,
    },
}


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("pgvector/pgvector:pg17", driver=None) as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def settings(database_url: str) -> Settings:
    return load_settings({"DATABASE_URL": database_url})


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
        # 002 seeds this row once; TRUNCATE removes it and migrations do not run again.
        seeded = conn.execute(
            "SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'account_groups'"
        ).fetchone()
        if seeded:
            conn.execute(
                "INSERT INTO account_groups (key, name) VALUES ('all-employees', 'All employees')"
            )


def make_client(app: TestClient) -> TestClient:
    # localhost keeps the session cookie off Secure, matching local HTTP.
    return TestClient(app.app, base_url="http://localhost")


@pytest.fixture
def app(settings: Settings, fake_llm: FakeLLM) -> Iterator[TestClient]:
    """The started app (migrations applied), with an empty database for each test.
    Yields an anonymous client; use `client_for` to act as a signed-in user."""
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        yield client
    _empty_database(settings.database_url)


def activate_director(client: TestClient) -> None:
    code = issue_setup_code(client.app.state.pool)  # type: ignore[attr-defined]
    response = client.post(
        "/api/activate/setup",
        json={
            "code": code,
            "username": DIRECTOR_USERNAME,
            "password": DIRECTOR_PASSWORD,
        },
    )
    assert response.status_code == 200
    assert response.cookies.get("clearance_session")


def _sign_in_company(app: TestClient) -> dict[str, TestClient]:
    director = make_client(app)
    activate_director(director)
    for key, name in COMPANY_GROUPS:
        created = director.post("/api/admin/groups", json={"key": key, "name": name})
        assert created.status_code == 201
    clients = {"director": director}
    for username, person in COMPANY_PEOPLE.items():
        if username == "director":
            updated = director.put(
                f"/api/admin/users/{director.get('/api/me').json()['id']}/access",
                json={"groups": person["groups"], "may_upload": person["may_upload"]},
            )
            assert updated.status_code == 200
            continue
        invited = director.post(
            "/api/admin/users",
            json={
                "username": username,
                "role": person["role"],
                "may_upload": person["may_upload"],
                "groups": person["groups"],
            },
        )
        assert invited.status_code == 201
        employee = make_client(app)
        activated = employee.post(
            "/api/activate/invite",
            json={
                "username": username,
                "key": invited.json()["key"],
                "password": person["password"],
            },
        )
        assert activated.status_code == 200
        clients[username] = employee
    return clients


@pytest.fixture
def client_for(app: TestClient) -> Callable[[str], TestClient]:
    """client_for("hr") -> a client signed in as that company account."""
    clients = _sign_in_company(app)

    def make(user_id: str) -> TestClient:
        return clients[user_id]

    return make
