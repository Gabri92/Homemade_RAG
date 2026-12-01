"""One question answered within the limits, with a fake LLM: no browser, no API call."""

import pytest

from homerag.demo.limits import UsageLedger
from homerag.interfaces.chat.answers import (
    UNAVAILABLE,
    History,
    header,
    privacy_note,
    respond,
    source_panel,
)
from homerag.interfaces.chat.documents import ChatDocument
from homerag.llm import Completion, LLMRequest, LLMUnavailableError
from homerag.models import Citation, Passage
from tests.conftest import BASE, CHUNKS, ENTRY, IP, QUESTION, FakeLLM, chat_document


def ask(
    question: str, doc: ChatDocument, ledger: UsageLedger
) -> tuple[History, list[str], dict[str, str]]:
    return respond(question, [], doc, ledger, IP)


def test_respond_adds_the_turn_with_each_cited_chunk_and_its_panel(ledger: UsageLedger) -> None:
    history, labels, panels = ask(QUESTION, chat_document("Eight weeks [1]."), ledger)

    assert [m["role"] for m in history] == ["user", "assistant", "assistant"]
    assert "$0.0004 (paid)" in history[1]["content"]  # the cost under the answer
    assert history[2]["metadata"]["title"] == "[1] Training periods > Base, p. 12"
    assert history[2]["content"] == CHUNKS[0].text  # the whole chunk the model read
    assert labels == ["[1] Training periods > Base, p. 12"]
    assert f"<mark>{CHUNKS[0].text}</mark>" in panels[labels[0]]


def test_respond_ignores_an_empty_question(ledger: UsageLedger) -> None:
    assert ask("   ", chat_document("never used"), ledger) == ([], [], {})


def test_the_cost_of_each_answer_goes_to_the_ledger(ledger: UsageLedger) -> None:
    ask(QUESTION, chat_document("Eight weeks [1]."), ledger)

    assert ledger.spend.total_usd == pytest.approx(0.0004)


def test_a_question_over_a_limit_gets_the_reason_and_no_llm_call(ledger: UsageLedger) -> None:
    llm = FakeLLM("Eight weeks [1].", cost_usd=0.002)  # more than the daily budget
    ask(QUESTION, chat_document("", llm), ledger)

    history, labels, panels = ask(QUESTION, chat_document("", llm), ledger)

    assert len(llm.requests) == 1
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == QUESTION
    assert "budget for this demo is used up" in history[1]["content"]
    assert (labels, panels) == ([], {})


def test_only_the_suggested_questions_reach_the_cached_llm(ledger: UsageLedger) -> None:
    suggested_llm, visitor_llm = FakeLLM("Eight weeks [1]."), FakeLLM("Eight weeks [1].")
    doc = chat_document("", suggested_llm, visitor_llm)

    ask(QUESTION, doc, ledger)  # one of ENTRY's suggested questions
    ask("How long is the base period in weeks?", doc, ledger)

    assert len(suggested_llm.requests) == 1
    assert len(visitor_llm.requests) == 1


def test_the_api_not_answering_gets_a_plain_message(ledger: UsageLedger) -> None:
    def down(request: LLMRequest) -> Completion:
        raise LLMUnavailableError("over the spend limit")

    history, labels, panels = ask(QUESTION, chat_document("", FakeLLM(down)), ledger)

    assert history[1]["content"] == UNAVAILABLE
    assert (labels, panels) == ([], {})
    assert ledger.spend.total_usd == 0


def test_a_chunk_across_two_sections_opens_once_per_section_in_the_panel(
    ledger: UsageLedger,
) -> None:
    history, labels, panels = ask(QUESTION, chat_document("Then build [2]."), ledger)

    assert len(history) == 3
    assert labels == ["[2] Training periods > Base", "[2] Training periods > Build"]
    assert "<mark>Then comes</mark>" in panels[labels[0]]
    assert "<mark>the build period.</mark>" in panels[labels[1]]


def test_panel_escapes_the_text_and_links_the_book_and_license() -> None:
    citation = Citation(1, "base#1", "base", BASE.path, "12")

    html = source_panel(Passage(citation, "a < b ", "read", " after"), ENTRY)

    assert "a &lt; b <mark>read</mark> after" in html
    assert 'href="https://example.org/book"' in html
    assert 'href="https://creativecommons.org/licenses/by/4.0/"' in html


def test_header_links_the_book_online() -> None:
    assert "[Read the book online](https://example.org/book)" in header(ENTRY)


def test_privacy_note_links_the_notice_when_there_is_one() -> None:
    note = privacy_note("https://example.org/readme#privacy")
    assert "personal or health data" in note
    assert 'href="https://example.org/readme#privacy" target="_blank"' in note


def test_privacy_note_without_a_notice_only_warns() -> None:
    assert "href" not in privacy_note(None)
