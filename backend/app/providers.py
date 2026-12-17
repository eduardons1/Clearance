"""The only module that imports provider SDKs (constitution, Principle III).

Two code paths: the Anthropic SDK for LLM_PROVIDER=anthropic, and the OpenAI SDK pointed at a
base URL for everything else (OpenAI, OpenRouter, Ollama, any OpenAI-compatible server).
Embeddings always use the OpenAI SDK; Anthropic has no embeddings API.

Tests replace embed, complete and stream_answer with fakes, so the rest of the app never
needs a live model.
"""

from collections.abc import Iterator
from functools import cache

import anthropic
import openai

from app.config import Settings, load_settings

# Answers cite a few passages; this leaves ample room without risking SDK timeouts.
ANTHROPIC_MAX_TOKENS = 16000


@cache
def _settings() -> Settings:
    return load_settings()


@cache
def _llm_openai() -> openai.OpenAI:
    s = _settings()
    # Ollama and some local servers need no key, but the SDK requires a value
    return openai.OpenAI(base_url=s.llm_base_url, api_key=s.llm_api_key or "unused")


@cache
def _llm_anthropic() -> anthropic.Anthropic:
    s = _settings()
    return anthropic.Anthropic(api_key=s.llm_api_key, base_url=s.llm_base_url)


@cache
def _embedding_client() -> openai.OpenAI:
    s = _settings()
    return openai.OpenAI(base_url=s.embedding_base_url, api_key=s.embedding_api_key or "unused")


def embed(texts: list[str]) -> list[list[float]]:
    """One vector per text, in input order."""
    response = _embedding_client().embeddings.create(model=_settings().embedding_model, input=texts)
    return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]


def stream_answer(system: str, user: str) -> Iterator[str]:
    """Yield the model's answer as text fragments, as they arrive."""
    s = _settings()
    if s.llm_provider == "anthropic":
        with _llm_anthropic().messages.stream(
            model=s.llm_model,
            max_tokens=ANTHROPIC_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            yield from stream.text_stream
        return

    chunks = _llm_openai().chat.completions.create(
        model=s.llm_model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        stream=True,
    )
    for chunk in chunks:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


def complete(system: str, user: str) -> str:
    """The model's full answer as one string (used for question rewriting)."""
    return "".join(stream_answer(system, user))
