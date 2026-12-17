"""Citation markers and question rewriting (research R1, R3)."""

from app import answer
from app.retrieval import Passage
from conftest import FakeLLM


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
