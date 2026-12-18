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

# The vector column's size (migrations/001_init.sql): bge-m3's output.
EMBEDDING_DIM = 1024
# Answers cite a few passages; this leaves ample room without risking SDK timeouts.
ANTHROPIC_MAX_TOKENS = 16000


class ProviderError(Exception):
    """The model provider could not be reached, timed out, or rejected the request."""


# every SDK failure (connection, timeout, auth, any error status) derives from APIError
_SDK_ERRORS = (openai.APIError, anthropic.APIError)


def _provider_error(error: Exception) -> ProviderError:
    # only the class name: SDK messages can echo keys or URLs; the cause keeps the details
    return ProviderError(type(error).__name__)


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
    s = _settings()
    openai_itself = s.embedding_provider == "openai" and s.embedding_base_url is None
    try:
        response = _embedding_client().embeddings.create(
            model=s.embedding_model,
            input=texts,
            # OpenAI's own API shortens text-embedding-3 vectors to any size; other servers
            # (a custom base URL) may reject the field for models that cannot shorten
            dimensions=EMBEDDING_DIM if openai_itself else openai.omit,
        )
    except _SDK_ERRORS as error:
        raise _provider_error(error) from error
    vectors = [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
    if vectors and len(vectors[0]) != EMBEDDING_DIM:
        # a ValueError's message becomes the document's visible failure reason
        raise ValueError(
            f"The embedding model returned {len(vectors[0])} dimensions; the index stores"
            f" {EMBEDDING_DIM}. Use a model with {EMBEDDING_DIM} dimensions"
            " (see deploy/.env.example)."
        )
    return vectors


def stream_answer(system: str, user: str) -> Iterator[str]:
    """Yield the model's answer as text fragments, as they arrive."""
    s = _settings()
    try:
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
            # On CPU, qwen3's hidden reasoning took most of each answer's 1-3 minutes; Ollama
            # skips it with "none" and ignores the field for models that do not reason.
            # Other providers get their default: valid values depend on the model there.
            reasoning_effort="none" if s.llm_provider == "ollama" else openai.omit,
        )
        for chunk in chunks:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    except _SDK_ERRORS as error:
        raise _provider_error(error) from error


def complete(system: str, user: str) -> str:
    """The model's full answer as one string (used for question rewriting)."""
    s = _settings()
    if s.llm_provider != "anthropic":
        return "".join(stream_answer(system, user))
    try:
        message = _llm_anthropic().messages.create(
            model=s.llm_model,
            max_tokens=ANTHROPIC_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except _SDK_ERRORS as error:
        raise _provider_error(error) from error
    return "".join(block.text for block in message.content if block.type == "text")
