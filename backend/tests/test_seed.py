"""Demo data seeding (T030): demo-data/manifest.json loaded on first start."""

import json

import psycopg
from fastapi.testclient import TestClient

from app.config import Settings
from app.seed import DEMO_DATA, seed
from conftest import FakeLLM


def documents(settings: Settings) -> dict[str, tuple[list[str], str, str]]:
    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT title, allowed_principals, uploaded_by, status FROM documents"
        ).fetchall()
    return {title: (allowed, uploaded_by, status) for title, allowed, uploaded_by, status in rows}


def test_seed_loads_every_manifest_entry_with_its_groups(
    app: TestClient, fake_llm: FakeLLM, settings: Settings
):
    manifest = json.loads((DEMO_DATA / "manifest.json").read_text(encoding="utf-8"))

    seed(app.app.state.pool, settings.embedding_model)  # type: ignore[attr-defined]

    loaded = documents(settings)
    assert set(loaded) == {entry["title"] for entry in manifest["documents"]}
    for entry in manifest["documents"]:
        allowed, uploaded_by, status = loaded[entry["title"]]
        assert allowed == [f"group:{group}" for group in entry["groups"]]
        assert uploaded_by == "director"
        assert status == "ready", entry["title"]
    # the no-group memo is the only document nobody can read
    assert [title for title, (allowed, _, _) in loaded.items() if not allowed] == [
        "Acquisition Memo"
    ]


def test_seed_does_nothing_when_documents_exist(
    client_for, fake_llm: FakeLLM, settings: Settings
):
    hr = client_for("hr")
    upload = hr.post(
        "/api/documents",
        files={"file": ("note.md", b"# Note\n\nHello.\n", "text/markdown")},
        data={"groups": ["hr"]},
    )
    assert upload.status_code == 201

    seed(hr.app.state.pool, settings.embedding_model)  # type: ignore[attr-defined]

    assert list(documents(settings)) == ["note"]
