"""Ask a question: retrieve under the caller's principals, stream, then verify citations."""

import json
import logging
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app import providers
from app.answer import NOT_FOUND, answer_prompt, standalone_question, verify_answer
from app.api.deps import CurrentUser, index_ready, pool_of, settings_of
from app.identity import principals
from app.persistence.conversations import begin_turn, save_assistant_message
from app.retrieval import retrieve
from app.schemas import ChatRequest

log = logging.getLogger(__name__)

router = APIRouter()


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/api/chat", response_class=StreamingResponse)
def chat(request: Request, user: CurrentUser, body: ChatRequest) -> StreamingResponse:
    if not index_ready(request):
        raise HTTPException(
            409,
            "The configured embedding model differs from the indexed one."
            " Run `python -m app.reindex` before asking questions.",
        )
    pool = pool_of(request)
    settings = settings_of(request)
    started = begin_turn(pool, user.id, body.conversation_id, body.question)
    if started is None:
        raise HTTPException(404, "Conversation not found.")
    conversation_id, history = started
    message_id = uuid4()

    def save_answer(
        question: str, content: str, citations: list[dict[str, Any]], not_found: bool
    ) -> None:
        save_assistant_message(
            pool,
            message_id=message_id,
            conversation_id=conversation_id,
            content=content,
            standalone_question=question,
            citations=citations,
            not_found=not_found,
        )

    def events() -> Iterator[str]:
        yield sse("meta", {"conversation_id": str(conversation_id), "message_id": str(message_id)})
        try:
            # retrieval runs again on every turn with the user's current principals;
            # nothing from earlier answers is reused (constitution, Principle I)
            question = standalone_question(history, body.question)  # type: ignore[arg-type]
            passages = retrieve(pool, principals(user), question, settings.retrieval_min_similarity)
            if not passages:  # the gate: no model call (R2)
                save_answer(question, NOT_FOUND, [], True)
                yield sse("done", {"content": NOT_FOUND, "citations": [], "not_found": True})
                return
            streamed = []
            for text in providers.stream_answer(*answer_prompt(question, passages)):
                streamed.append(text)
                yield sse("token", {"text": text})
            result = verify_answer("".join(streamed), passages)
        except Exception as error:
            # details only in the log: provider errors can echo keys or URLs
            log.exception("Chat failed for conversation %s", conversation_id)
            if isinstance(error, providers.ProviderError):
                message = (
                    "The model provider could not be reached or rejected the request."
                    " Check the model provider settings."
                )
            else:
                message = "The answer could not be generated."
            # no assistant message is stored: the question can simply be asked again
            yield sse("error", {"message": message})
            return
        save_answer(
            question,
            result.content,
            [{"marker": c.marker, "chunk_id": c.passage_id} for c in result.citations],
            result.not_found,
        )
        citations = [c.model_dump() for c in result.citations]
        yield sse(
            "done",
            {"content": result.content, "citations": citations, "not_found": result.not_found},
        )

    # no-transform: Next would gzip the stream and hold the text back until the answer ends
    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform"},
    )
