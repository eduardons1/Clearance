"""Prompts and citation verification (research R1, R3).

The model sees passages numbered [1]..[k] and cites them with inline markers. After the
stream ends, markers are checked against the passages retrieved for this user and request:
markers outside that set are removed, and an answer left with no valid citation becomes
"not found" (constitution, Principle II).
"""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from app import providers
from app.retrieval import Passage

NOT_FOUND = "I could not find this in the documents you have access to."

MARKER = re.compile(r"\[(\d+)\]")
# Reasoning models served by Ollama (e.g. qwen3) may emit their reasoning inline
THINKING = re.compile(r"<think>.*?</think>\s*", re.DOTALL)

ANSWER_SYSTEM = """You answer questions using only the numbered passages provided.
Rules:
- Every sentence that states a fact must end with the marker of the passage it comes from,
  such as [1], or [1][3] for several.
- Use only facts from the passages, never your own knowledge.
- If the passages do not answer the question, say that you could not find it, with no markers.
- When passages conflict, say so and cite both.
- Answer in the language of the question, briefly."""

REWRITE_SYSTEM = """Rewrite the user's last question as one standalone question that can be
understood without the earlier ones. Use the earlier questions only to resolve references
such as "it", "that" or "and for contractors?". Reply with the question only."""


class Citation(BaseModel):
    marker: int
    passage_id: str
    document_title: str
    heading_path: str
    page: int | None
    state: Literal["ok", "document_removed", "access_removed"] = "ok"


@dataclass(frozen=True)
class VerifiedAnswer:
    content: str
    citations: list[Citation]
    not_found: bool


def parse_markers(text: str) -> list[int]:
    """Marker numbers in order of first appearance."""
    return list(dict.fromkeys(int(n) for n in MARKER.findall(text)))


def answer_prompt(question: str, passages: list[Passage]) -> tuple[str, str]:
    """(system, user) for the answer call; passage n is cited as [n]."""
    blocks = []
    for n, passage in enumerate(passages, start=1):
        source = passage.document_title
        if passage.heading_path:
            source += f" > {passage.heading_path}"
        if passage.page is not None:
            source += f" (page {passage.page})"
        blocks.append(f"[{n}] {source}\n{passage.text}")
    return ANSWER_SYSTEM, "Passages:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def verify_answer(text: str, passages: list[Passage]) -> VerifiedAnswer:
    """Keep only markers that point at a retrieved passage; no valid marker means not found."""
    # shortcut(M4): dropped markers are not counted; the M4 query log records them
    text = THINKING.sub("", text)

    def keep_valid(match: re.Match[str]) -> str:
        return match.group(0) if 1 <= int(match.group(1)) <= len(passages) else ""

    content = re.sub(r"\s*\[(\d+)\]", keep_valid, text).strip()
    citations = [
        Citation(
            marker=n,
            passage_id=passages[n - 1].id,
            document_title=passages[n - 1].document_title,
            heading_path=passages[n - 1].heading_path,
            page=passages[n - 1].page,
        )
        for n in parse_markers(content)
    ]
    if not citations:
        return VerifiedAnswer(content=NOT_FOUND, citations=[], not_found=True)
    return VerifiedAnswer(content=content, citations=citations, not_found=False)


def standalone_question(history: list[tuple[str, str]], question: str) -> str:
    """The question to retrieve with. Follow-ups are rewritten from the user's earlier
    questions only: earlier answers may quote documents the user can no longer read (R3)."""
    earlier = [content for role, content in history if role == "user"]
    if not earlier:
        return question
    user = (
        "Earlier questions:\n"
        + "\n".join(f"- {q}" for q in earlier)
        + f"\n\nLast question: {question}"
    )
    rewritten = THINKING.sub("", providers.complete(REWRITE_SYSTEM, user)).strip()
    return rewritten or question
