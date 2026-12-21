"""Demo data seeding: demo-data/manifest.json loaded by python -m app.admin seed-demo."""

import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import admin
from app.config import Settings
from app.seed import DEMO_DATA, seed
from conftest import FakeLLM, activate_director


def documents(settings: Settings) -> dict[str, tuple[list[str], str, str]]:
    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT title, allowed_principals, uploaded_by, status FROM documents"
        ).fetchall()
    return {title: (allowed, uploaded_by, status) for title, allowed, uploaded_by, status in rows}


def test_seed_loads_every_manifest_entry_with_its_groups(
    app: TestClient, fake_llm: FakeLLM, settings: Settings
):
    activate_director(app)
    director_id = app.get("/api/me").json()["id"]
    manifest = json.loads((DEMO_DATA / "manifest.json").read_text(encoding="utf-8"))

    loaded = seed(app.app.state.pool, settings.embedding_model, director_id)  # type: ignore[attr-defined]

    assert loaded == len(manifest["documents"])
    stored = documents(settings)
    assert set(stored) == {entry["title"] for entry in manifest["documents"]}
    for entry in manifest["documents"]:
        allowed, uploaded_by, status = stored[entry["title"]]
        assert allowed == [f"group:{group}" for group in entry["groups"]]
        assert uploaded_by == director_id
        assert status == "ready", entry["title"]
    # the no-group memo is the only document nobody can read
    assert [title for title, (allowed, _, _) in stored.items() if not allowed] == [
        "Acquisition Memo"
    ]
    groups = {row["key"] for row in app.get("/api/admin/groups").json()}
    assert set(manifest["groups"]) <= groups
    assert set(manifest["groups"]) <= set(app.get("/api/me").json()["groups"])


def test_seed_refuses_when_documents_exist(
    client_for, fake_llm: FakeLLM, settings: Settings
):
    hr = client_for("hr")
    upload = hr.post(
        "/api/documents",
        files={"file": ("note.md", b"# Note\n\nHello.\n", "text/markdown")},
        data={"groups": ["hr"]},
    )
    assert upload.status_code == 201
    director = client_for("director")
    director_id = director.get("/api/me").json()["id"]

    with pytest.raises(RuntimeError, match="Documents already exist"):
        seed(director.app.state.pool, settings.embedding_model, director_id)  # type: ignore[attr-defined]

    assert list(documents(settings)) == ["note"]


def test_seed_demo_cli_refuses_without_a_director(
    app: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    with pytest.raises(SystemExit, match="setup"):
        admin.main(["seed-demo"])


def test_director_can_delete_a_seeded_document(
    app: TestClient, fake_llm: FakeLLM, settings: Settings
):
    activate_director(app)
    director_id = app.get("/api/me").json()["id"]
    seed(app.app.state.pool, settings.embedding_model, director_id)  # type: ignore[attr-defined]

    # every document with a group is readable by the director, not only all-employees ones
    listed = app.get("/api/documents").json()
    assert len(listed) == 10  # all but the no-group Acquisition Memo
    salary = next(row for row in listed if row["title"] == "Salary Bands")  # group: hr
    deleted = app.delete(f"/api/documents/{salary['id']}")
    assert deleted.status_code == 204
    titles = {row["title"] for row in app.get("/api/documents").json()}
    assert "Salary Bands" not in titles
