"""Citation markers, question rewriting (research R1, R3) and model providers (US3)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2  # the SDKs' own httpx; TestClient uses httpx
import openai
import pytest
from fastapi.testclient import TestClient
from test_ingest import upload
from test_leaks import VACATION, ask, events

from app import answer, providers
from app.config import Settings
from app.retrieval import Passage
from conftest import FakeLLM

# captured at import, before the fake_llm fixture replaces it
REAL_STREAM_ANSWER = providers.stream_answer
REQUEST = httpx2.Request("POST", "http://provider.test/v1")
SECRET_KEY = "sk-secret-0042"


def passage(n: int) -> Passage:
    return Passage(
        id=f"chunk-{n}",
        document_id=f"doc-{n}",
        document_title=f"Doc {n}",
        heading_path=f"Doc {n} > Section",
        page=n,
        text=f"Passage text {n}.",
    )


PASSAGES = [passage(1), passage(2), passage(3)]


def test_parse_markers_single_and_adjacent():
    assert answer.parse_markers("New hires get 20 days [2].") == [2]
    assert answer.parse_markers("Both apply [1][3], see also [2].") == [1, 3, 2]


def test_parse_markers_ignores_repeats_and_non_markers():
    assert answer.parse_markers("A [1]. B [1]. List [a] and [ 2 ] are not markers.") == [1]


def test_valid_markers_become_citations():
    result = answer.verify_answer(
        "New hires get 20 days [2]. Contractors get none [1][3].", PASSAGES
    )

    assert result.not_found is False
    assert result.content == "New hires get 20 days [2]. Contractors get none [1][3]."
    assert [(c.marker, c.passage_id) for c in result.citations] == [
        (2, "chunk-2"),
        (1, "chunk-1"),
        (3, "chunk-3"),
    ]
    first = result.citations[0]
    assert (first.document_title, first.heading_path, first.page, first.state) == (
        "Doc 2",
        "Doc 2 > Section",
        2,
        "ok",
    )


def test_markers_outside_the_retrieved_set_are_removed():
    result = answer.verify_answer("Twenty days [1][7]. Also prorated [0][4].", PASSAGES)

    assert result.content == "Twenty days [1]. Also prorated."
    assert [c.marker for c in result.citations] == [1]


def test_inline_reasoning_is_removed_from_the_answer():
    result = answer.verify_answer("<think>Passage 2 says 20.</think>\nTwenty days [2].", PASSAGES)

    assert result.content == "Twenty days [2]."


def test_zero_valid_citations_becomes_not_found():
    for text in ("Twenty days, from my general knowledge.", "Twenty days [9]."):
        result = answer.verify_answer(text, PASSAGES)
        assert result.not_found is True
        assert result.citations == []
        assert result.content == answer.NOT_FOUND


def test_first_question_is_used_as_is_without_a_model_call(fake_llm: FakeLLM):
    assert answer.standalone_question([], "How many vacation days?") == "How many vacation days?"
    assert fake_llm.prompts == []


def test_rewrite_sees_prior_questions_and_no_earlier_answers(fake_llm: FakeLLM):
    fake_llm.rewrite = "How many vacation days do contractors get?"
    history = [
        ("user", "How many vacation days do new employees get?"),
        ("assistant", "New employees get 20 days [1]. SECRET-ANSWER-TEXT"),
        ("user", "Is that prorated?"),
        ("assistant", "Yes, prorated monthly [2]. OTHER-ANSWER-TEXT"),
    ]

    question = answer.standalone_question(history, "And for contractors?")

    assert question == "How many vacation days do contractors get?"
    assert len(fake_llm.prompts) == 1
    call, system, user = fake_llm.prompts[0]
    assert call == "complete"
    prompt = system + user
    assert "How many vacation days do new employees get?" in prompt
    assert "Is that prorated?" in prompt
    assert "And for contractors?" in prompt
    assert "SECRET-ANSWER-TEXT" not in prompt
    assert "OTHER-ANSWER-TEXT" not in prompt


# --- providers (spec US3): the SDKs are replaced at the client, so the real branching,
# request shape and error mapping in app.providers run


def use_provider(monkeypatch: pytest.MonkeyPatch, settings: Settings, provider: str) -> None:
    configured = replace(settings, llm_provider=provider, llm_model="model-x")
    monkeypatch.setattr(providers, "_settings", lambda: configured)


def raising(error: Exception) -> Callable[..., Any]:
    def call(**_: Any) -> Any:
        raise error

    return call


@pytest.fixture
def anthropic_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []

    @contextmanager
    def stream(**kwargs: Any) -> Iterator[Any]:
        calls.append(("stream", kwargs))
        yield SimpleNamespace(text_stream=iter(["Twenty ", "days [1]."]))

    def create(**kwargs: Any) -> Any:
        calls.append(("create", kwargs))
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="Rewritten?")])

    client = SimpleNamespace(messages=SimpleNamespace(stream=stream, create=create))
    monkeypatch.setattr(providers, "_llm_anthropic", lambda: client)
    monkeypatch.setattr(providers, "_llm_openai", raising(AssertionError("OpenAI SDK used")))
    return calls


def test_anthropic_provider_routes_to_the_anthropic_sdk(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, anthropic_calls: list[Any]
):
    use_provider(monkeypatch, settings, "anthropic")

    assert "".join(providers.stream_answer("SYSTEM", "USER")) == "Twenty days [1]."
    assert providers.complete("SYSTEM", "USER") == "Rewritten?"

    assert [name for name, _ in anthropic_calls] == ["stream", "create"]
    for _, kwargs in anthropic_calls:
        assert kwargs["model"] == "model-x"
        assert kwargs["system"] == "SYSTEM"
        assert kwargs["messages"] == [{"role": "user", "content": "USER"}]


@pytest.mark.parametrize(
    ("provider", "error"),
    [
        ("openai", openai.APIConnectionError(request=REQUEST)),
        ("openai", openai.APITimeoutError(request=REQUEST)),
        (
            "openai",
            openai.AuthenticationError(
                f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
            ),
        ),
        ("anthropic", anthropic.APIConnectionError(request=REQUEST)),
        (
            "anthropic",
            anthropic.AuthenticationError(
                f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
            ),
        ),
    ],
)
def test_sdk_errors_become_one_provider_error(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, provider: str, error: Exception
):
    use_provider(monkeypatch, settings, provider)
    failing = raising(error)
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=failing)),
        messages=SimpleNamespace(stream=failing, create=failing),
    )
    monkeypatch.setattr(providers, "_llm_openai", lambda: client)
    monkeypatch.setattr(providers, "_llm_anthropic", lambda: client)

    with pytest.raises(providers.ProviderError):
        list(providers.stream_answer("SYSTEM", "USER"))
    with pytest.raises(providers.ProviderError):
        providers.complete("SYSTEM", "USER")


def test_provider_failure_streams_an_error_and_stores_no_answer(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    client_for: Callable[[str], TestClient],
):
    director = client_for("director")
    uploaded = upload(director, "vacation.md", VACATION, "text/markdown", ["all-employees"])
    assert uploaded.status_code == 201
    use_provider(monkeypatch, settings, "openai")
    monkeypatch.setattr(providers, "stream_answer", REAL_STREAM_ANSWER)
    rejected = openai.AuthenticationError(
        f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
    )
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=raising(rejected)))
    )
    monkeypatch.setattr(providers, "_llm_openai", lambda: client)

    response = ask(director, "How many vacation days do new employees get?")

    received = events(response)
    assert "done" not in received
    assert "model provider" in received["error"]["message"]
    assert SECRET_KEY not in response.text
    conversation = director.get(f"/api/conversations/{received['meta']['conversation_id']}")
    assert [m["role"] for m in conversation.json()["messages"]] == ["user"]


@pytest.mark.parametrize(("provider", "expected"), [("ollama", "none"), ("openai", openai.omit)])
def test_reasoning_is_turned_off_only_for_ollama(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, provider: str, expected: object
):
    use_provider(monkeypatch, settings, provider)
    sent: list[dict[str, Any]] = []

    def create(**kwargs: Any) -> Any:
        sent.append(kwargs)
        delta = SimpleNamespace(content="Paris")
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(providers, "_llm_openai", lambda: client)

    assert "".join(providers.stream_answer("SYSTEM", "USER")) == "Paris"
    assert sent[0]["reasoning_effort"] == expected  # omit: the SDK drops the field


# --- embeddings: the index stores 1024 dimensions (migrations/001_init.sql)

REAL_EMBED = providers.embed


def fake_embedding_client(dimensions: int, sent: list[dict[str, Any]]) -> Any:
    def create(**kwargs: Any) -> Any:
        sent.append(kwargs)
        vectors = [
            SimpleNamespace(index=i, embedding=[0.1] * dimensions)
            for i in range(len(kwargs["input"]))
        ]
        return SimpleNamespace(data=vectors)

    return SimpleNamespace(embeddings=SimpleNamespace(create=create))


@pytest.mark.parametrize(
    ("provider", "base_url", "expected"),
    [
        ("openai", None, 1024),
        ("openai", "http://vllm.test/v1", openai.omit),
        ("ollama", "http://ollama:11434/v1", openai.omit),
    ],
)
def test_only_openai_itself_is_asked_for_the_index_dimensions(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    provider: str,
    base_url: str | None,
    expected: object,
):
    configured = replace(settings, embedding_provider=provider, embedding_base_url=base_url)
    monkeypatch.setattr(providers, "_settings", lambda: configured)
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(providers, "_embedding_client", lambda: fake_embedding_client(1024, sent))

    assert len(providers.embed(["a", "b"])) == 2
    assert sent[0]["dimensions"] == expected  # omit: the SDK drops the field


def test_wrong_embedding_size_fails_the_document_with_a_clear_reason(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, client_for: Callable[[str], TestClient]
):
    configured = replace(settings, embedding_provider="ollama")
    monkeypatch.setattr(providers, "_settings", lambda: configured)
    monkeypatch.setattr(providers, "embed", REAL_EMBED)
    monkeypatch.setattr(providers, "_embedding_client", lambda: fake_embedding_client(1536, []))
    director = client_for("director")

    uploaded = upload(director, "vacation.md", VACATION, "text/markdown")
    (document,) = director.get("/api/documents").json()

    assert uploaded.status_code == 201
    assert document["status"] == "failed"
    assert document["error"] == (
        "The embedding model returned 1536 dimensions; the index stores 1024."
        " Use a model with 1024 dimensions (see deploy/.env.example)."
    )


@pytest.mark.parametrize(
    "error",
    [
        openai.APIConnectionError(request=REQUEST),
        openai.APITimeoutError(request=REQUEST),
        openai.AuthenticationError(
            f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
        ),
    ],
)
def test_embedding_sdk_errors_become_one_provider_error(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, error: Exception
):
    configured = replace(settings, embedding_provider="ollama")
    monkeypatch.setattr(providers, "_settings", lambda: configured)
    client = SimpleNamespace(embeddings=SimpleNamespace(create=raising(error)))
    monkeypatch.setattr(providers, "_embedding_client", lambda: client)

    with pytest.raises(providers.ProviderError):
        providers.embed(["a"])


def test_embedding_provider_failure_fails_the_document_with_a_fixed_reason(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, client_for: Callable[[str], TestClient]
):
    configured = replace(settings, embedding_provider="ollama")
    monkeypatch.setattr(providers, "_settings", lambda: configured)
    monkeypatch.setattr(providers, "embed", REAL_EMBED)
    rejected = openai.AuthenticationError(
        f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=raising(rejected)))
    monkeypatch.setattr(providers, "_embedding_client", lambda: client)
    director = client_for("director")

    uploaded = upload(director, "vacation.md", VACATION, "text/markdown")
    (document,) = director.get("/api/documents").json()

    assert uploaded.status_code == 201
    assert document["status"] == "failed"
    assert document["error"] == (
        "The embedding provider could not be reached or rejected the request."
        " Check the embedding provider settings."
    )
    assert SECRET_KEY not in document["error"]


def test_embedding_provider_failure_streams_an_error_and_stores_no_answer(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    client_for: Callable[[str], TestClient],
):
    director = client_for("director")
    uploaded = upload(director, "vacation.md", VACATION, "text/markdown", ["all-employees"])
    assert uploaded.status_code == 201
    configured = replace(settings, embedding_provider="ollama")
    monkeypatch.setattr(providers, "_settings", lambda: configured)
    monkeypatch.setattr(providers, "embed", REAL_EMBED)
    rejected = openai.AuthenticationError(
        f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=REQUEST), body=None
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=raising(rejected)))
    monkeypatch.setattr(providers, "_embedding_client", lambda: client)

    response = ask(director, "How many vacation days do new employees get?")

    received = events(response)
    assert "done" not in received
    assert "model provider" in received["error"]["message"]
    assert SECRET_KEY not in response.text
    conversation = director.get(f"/api/conversations/{received['meta']['conversation_id']}")
    assert [m["role"] for m in conversation.json()["messages"]] == ["user"]
