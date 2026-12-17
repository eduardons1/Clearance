import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.main import create_app

BASE = {"DATABASE_URL": "postgresql://unused", "DEMO_MODE": "true"}


def test_demo_mode_requires_demo_mode_true():
    for demo_mode in ("", "false", "yes"):
        with pytest.raises(SystemExit, match="DEMO_MODE=true"):
            load_settings({**BASE, "AUTH_MODE": "demo", "DEMO_MODE": demo_mode})


def test_demo_mode_logs_a_warning(caplog: pytest.LogCaptureFixture):
    load_settings(BASE)
    assert "DEMO_MODE is on" in caplog.text


def test_openai_compatible_requires_base_url():
    with pytest.raises(SystemExit, match="LLM_BASE_URL"):
        load_settings({**BASE, "LLM_PROVIDER": "openai_compatible"})

    settings = load_settings(
        {**BASE, "LLM_PROVIDER": "openai_compatible", "LLM_BASE_URL": "http://vllm:8000/v1"}
    )
    assert settings.llm_base_url == "http://vllm:8000/v1"


def _write_index_meta(database_url: str, embedding_model: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO index_meta (embedding_model, embedding_dim) VALUES (%s, 1024)",
            (embedding_model,),
        )


def _index_ready(settings: Settings) -> bool:
    with TestClient(create_app(settings)) as client:
        return client.get("/api/health").json()["index_ready"]


def test_mismatched_index_meta_sets_index_ready_false(app: TestClient, settings: Settings):
    _write_index_meta(settings.database_url, "another-model")
    assert _index_ready(settings) is False


def test_matching_index_meta_keeps_index_ready(app: TestClient, settings: Settings):
    _write_index_meta(settings.database_url, settings.embedding_model)
    assert _index_ready(settings) is True
