"""Settings from environment variables, checked once at startup.

Invalid configuration stops the process with a message naming the variable to fix,
instead of failing later on the first request.
"""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass

log = logging.getLogger(__name__)

AUTH_MODES = {"demo"}  # shortcut(M2): OIDC joins as a second mode
LLM_PROVIDERS = {"anthropic", "openai", "openrouter", "ollama", "openai_compatible"}
EMBEDDING_PROVIDERS = {"ollama", "openai"}

OLLAMA_URL = "http://ollama:11434/v1"
# None means the provider SDK's own default endpoint
LLM_BASE_URLS: dict[str, str | None] = {
    "anthropic": None,
    "openai": None,
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": OLLAMA_URL,
    "openai_compatible": None,
}
EMBEDDING_BASE_URLS: dict[str, str | None] = {"ollama": OLLAMA_URL, "openai": None}


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_mode: str
    demo_mode: bool
    seed_demo_data: bool
    llm_provider: str
    llm_model: str
    llm_base_url: str | None
    llm_api_key: str | None
    embedding_provider: str
    embedding_model: str
    embedding_base_url: str | None
    embedding_api_key: str | None
    retrieval_min_similarity: float


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    """Read and validate settings; raise SystemExit with a clear message when invalid."""

    def get(name: str, default: str = "") -> str:
        return env.get(name, "").strip() or default

    def choice(name: str, default: str, allowed: set[str]) -> str:
        value = get(name, default)
        if value not in allowed:
            raise SystemExit(f"{name}={value} is not supported; use one of {sorted(allowed)}.")
        return value

    database_url = get("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is not set.")

    auth_mode = choice("AUTH_MODE", "demo", AUTH_MODES)
    demo_mode = get("DEMO_MODE").lower() == "true"
    if auth_mode == "demo" and not demo_mode:
        raise SystemExit(
            "AUTH_MODE=demo lets anyone act as any demo user, so it requires DEMO_MODE=true. "
            "Set DEMO_MODE=true for a local demo; never expose such a deployment."
        )
    if demo_mode:
        log.warning("DEMO_MODE is on: identities are not authenticated. Do not expose this.")

    llm_provider = choice("LLM_PROVIDER", "ollama", LLM_PROVIDERS)
    llm_base_url = get("LLM_BASE_URL") or LLM_BASE_URLS[llm_provider]
    if llm_provider == "openai_compatible" and not llm_base_url:
        raise SystemExit("LLM_PROVIDER=openai_compatible requires LLM_BASE_URL.")

    embedding_provider = choice("EMBEDDING_PROVIDER", "ollama", EMBEDDING_PROVIDERS)

    raw_similarity = get("RETRIEVAL_MIN_SIMILARITY", "0.45")
    try:
        retrieval_min_similarity = float(raw_similarity)
    except ValueError:
        raise SystemExit(f"RETRIEVAL_MIN_SIMILARITY={raw_similarity} is not a number.") from None

    return Settings(
        database_url=database_url,
        auth_mode=auth_mode,
        demo_mode=demo_mode,
        seed_demo_data=get("SEED_DEMO_DATA").lower() == "true",
        llm_provider=llm_provider,
        llm_model=get("LLM_MODEL", "qwen3:8b"),
        llm_base_url=llm_base_url,
        llm_api_key=get("LLM_API_KEY") or None,
        embedding_provider=embedding_provider,
        embedding_model=get("EMBEDDING_MODEL", "bge-m3"),
        embedding_base_url=get("EMBEDDING_BASE_URL") or EMBEDDING_BASE_URLS[embedding_provider],
        embedding_api_key=get("EMBEDDING_API_KEY") or None,
        retrieval_min_similarity=retrieval_min_similarity,
    )
