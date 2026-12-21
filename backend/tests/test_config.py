import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.main import create_app

BASE = {"DATABASE_URL": "postgresql://unused"}


@pytest.mark.parametrize("provider", ["openai", "openrouter", "anthropic", "openai_compatible"])
def test_remote_llm_provider_is_rejected(provider: str):
    with pytest.raises(SystemExit, match="LLM_PROVIDER"):
        load_settings({**BASE, "LLM_PROVIDER": provider})


def test_remote_embedding_provider_is_rejected():
    with pytest.raises(SystemExit, match="EMBEDDING_PROVIDER"):
        load_settings({**BASE, "EMBEDDING_PROVIDER": "openai"})


def test_default_providers_are_ollama():
    settings = load_settings(BASE)
    assert settings.llm_provider == "ollama"
    assert settings.embedding_provider == "ollama"
    assert settings.llm_model == "qwen3:8b"
    assert settings.embedding_model == "bge-m3"
    assert settings.llm_base_url == "http://ollama:11434/v1"
    assert settings.embedding_base_url == "http://ollama:11434/v1"


def _write_index_meta(database_url: str, embedding_model: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO index_meta (embedding_model, embedding_dim) VALUES (%s, 1024)",
            (embedding_model,),
        )


def _index_ready(settings: Settings) -> bool:
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        return client.get("/api/health").json()["index_ready"]


def test_mismatched_index_meta_sets_index_ready_false(app: TestClient, settings: Settings):
    _write_index_meta(settings.database_url, "another-model")
    assert _index_ready(settings) is False


def test_matching_index_meta_keeps_index_ready(app: TestClient, settings: Settings):
    _write_index_meta(settings.database_url, settings.embedding_model)
    assert _index_ready(settings) is True
