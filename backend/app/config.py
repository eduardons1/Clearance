"""Settings from environment variables, checked once at startup.

Invalid configuration stops the process with a message naming the variable to fix,
instead of failing later on the first request.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass

# Any OpenAI-compatible server inside the network works; only Ollama is tested.
OLLAMA_URL = "http://ollama:11434/v1"


@dataclass(frozen=True)
class Settings:
    database_url: str
    llm_model: str
    llm_base_url: str
    embedding_model: str
    embedding_base_url: str
    retrieval_min_similarity: float


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    """Read and validate settings; raise SystemExit with a clear message when invalid."""

    def get(name: str, default: str = "") -> str:
        return env.get(name, "").strip() or default

    database_url = get("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is not set.")

    raw_similarity = get("RETRIEVAL_MIN_SIMILARITY", "0.45")
    try:
        retrieval_min_similarity = float(raw_similarity)
    except ValueError:
        raise SystemExit(f"RETRIEVAL_MIN_SIMILARITY={raw_similarity} is not a number.") from None

    return Settings(
        database_url=database_url,
        llm_model=get("LLM_MODEL", "qwen3:8b"),
        llm_base_url=get("LLM_BASE_URL") or OLLAMA_URL,
        embedding_model=get("EMBEDDING_MODEL", "bge-m3"),
        embedding_base_url=get("EMBEDDING_BASE_URL") or OLLAMA_URL,
        retrieval_min_similarity=retrieval_min_similarity,
    )
