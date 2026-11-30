"""The chat's handlers and layout with a fake LLM: no browser, no server, no API call."""

import logging
import threading
from concurrent.futures import Future
from pathlib import Path

import gradio as gr
import numpy as np
import pytest

from homerag.chunking import BLOCK_SEPARATOR
from homerag.config import DocumentEntry, LimitsConfig, load_experiment
from homerag.index import VectorIndex
from homerag.interfaces.chat import (
    UNAVAILABLE,
    ChatDocument,
    History,
    build_app,
    header,
    load_logged,
    respond,
    source_panel,
    suggestions,
)
from homerag.limits import UsageLedger
from homerag.llm import Completion, LLMRequest, LLMUnavailableError
from homerag.models import Block, Book, Chunk, Citation, Passage, Section, SectionRef
from homerag.qa import Resources
from tests.conftest import FakeLLM, fake_resources

CFG = load_experiment(Path("configs/experiments/baseline.yaml"))
ENTRY = DocumentEntry(
    title="Synthetic Training Book",
    author="A. Author",
    url="https://example.org/book",
    license="CC BY 4.0",
    license_url="https://creativecommons.org/licenses/by/4.0/",
    config=Path("configs/experiments/baseline.yaml"),
    suggested_questions=("How long is the base period?", "What comes after base?"),
)
QUESTION = "How long is the base period?"

BASE = SectionRef("base", ("Training periods", "Base"))
BUILD = SectionRef("build", ("Training periods", "Build"))
# A synthetic book and two chunks cut from it: the second runs from "base" into "build".
BOOK = Book(
    "b",
    (
        Section("base", "Base", 2, BASE.path, "body", True, (
            Block("paragraph", "Base lasts eight synthetic weeks.", "ch.xhtml"),
            Block("paragraph", "Then comes", "ch.xhtml"),
        )),
        Section("build", "Build", 2, BUILD.path, "body", True, (
            Block("paragraph", "the build period.", "ch.xhtml"),
        )),
    ),
)  # fmt: skip
CHUNKS = (
    Chunk("base#1", (BASE,), "Base lasts eight synthetic weeks.", "12"),
    Chunk("base#2", (BASE, BUILD), f"Then comes{BLOCK_SEPARATOR}the build period.", None),
)
INDEX = VectorIndex(CHUNKS, np.array([[1.0, 0.0], [0.6, 0.8]], dtype=np.float32))


LIMITS = LimitsConfig(
    _env_file=None,
    daily_budget_usd=0.001,
    total_budget_usd=1.0,
    visitor_questions_per_day=5,
    visitor_questions_per_minute=5,
    max_question_chars=100,
)
IP = "203.0.113.7"


def document(
    reply: str, llm: FakeLLM | None = None, visitor_llm: FakeLLM | None = None
) -> ChatDocument:
    """A document whose suggested and free questions share one fake LLM, unless told apart."""
    llm = llm or FakeLLM(reply)
    return ChatDocument(ENTRY, CFG, BOOK, loaded(llm), visitor_llm or llm)


def loaded(llm: FakeLLM) -> Future[Resources]:
    """Resources whose loading has already finished."""
    future: Future[Resources] = Future()
    future.set_result(fake_resources(INDEX, llm, CFG.language_gate))
    return future


@pytest.fixture
def ledger(tmp_path: Path) -> UsageLedger:
    return UsageLedger(tmp_path / "ledger.json", LIMITS)


def ask(
    question: str, doc: ChatDocument, ledger: UsageLedger
) -> tuple[History, list[str], dict[str, str]]:
    return respond(question, [], doc, ledger, IP)


def test_respond_adds_the_turn_with_each_cited_chunk_and_its_panel(ledger: UsageLedger) -> None:
    history, labels, panels = ask(QUESTION, document("Eight weeks [1]."), ledger)

    assert [m["role"] for m in history] == ["user", "assistant", "assistant"]
    assert "$0.0004 (paid)" in history[1]["content"]  # the cost under the answer
    assert history[2]["metadata"]["title"] == "[1] Training periods > Base, p. 12"
    assert history[2]["content"] == CHUNKS[0].text  # the whole chunk the model read
    assert labels == ["[1] Training periods > Base, p. 12"]
    assert f"<mark>{CHUNKS[0].text}</mark>" in panels[labels[0]]


def test_respond_ignores_an_empty_question(ledger: UsageLedger) -> None:
    assert ask("   ", document("never used"), ledger) == ([], [], {})


def test_the_cost_of_each_answer_goes_to_the_ledger(ledger: UsageLedger) -> None:
    ask(QUESTION, document("Eight weeks [1]."), ledger)

    assert ledger.spend.total_usd == pytest.approx(0.0004)


def test_a_question_over_a_limit_gets_the_reason_and_no_llm_call(ledger: UsageLedger) -> None:
    llm = FakeLLM("Eight weeks [1].", cost_usd=0.002)  # more than the daily budget
    ask(QUESTION, document("", llm), ledger)

    history, labels, panels = ask(QUESTION, document("", llm), ledger)

    assert len(llm.requests) == 1
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == QUESTION
    assert "budget for this demo is used up" in history[1]["content"]
    assert (labels, panels) == ([], {})


def test_only_the_suggested_questions_reach_the_cached_llm(ledger: UsageLedger) -> None:
    suggested_llm, visitor_llm = FakeLLM("Eight weeks [1]."), FakeLLM("Eight weeks [1].")
    doc = document("", suggested_llm, visitor_llm)

    ask(QUESTION, doc, ledger)  # one of ENTRY's suggested questions
    ask("How long is the base period in weeks?", doc, ledger)

    assert len(suggested_llm.requests) == 1
    assert len(visitor_llm.requests) == 1


def test_the_api_not_answering_gets_a_plain_message(ledger: UsageLedger) -> None:
    def down(request: LLMRequest) -> Completion:
        raise LLMUnavailableError("over the spend limit")

    history, labels, panels = ask(QUESTION, document("", FakeLLM(down)), ledger)

    assert history[1]["content"] == UNAVAILABLE
    assert (labels, panels) == ([], {})
    assert ledger.spend.total_usd == 0


def test_a_chunk_across_two_sections_opens_once_per_section_in_the_panel(
    ledger: UsageLedger,
) -> None:
    history, labels, panels = ask(QUESTION, document("Then build [2]."), ledger)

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


def test_build_app_lays_out_the_page(ledger: UsageLedger) -> None:
    assert isinstance(build_app([document("unused")], ledger), gr.Blocks)


def test_no_event_of_the_page_is_open_to_api_clients(ledger: UsageLedger) -> None:
    app = build_app([document("unused")], ledger)

    assert {dep.api_visibility for dep in app.fns.values()} == {"private"}


def test_suggested_questions_become_chat_examples() -> None:
    assert suggestions(ENTRY) == [
        {"text": "How long is the base period?"},
        {"text": "What comes after base?"},
    ]


def test_the_empty_chat_shows_the_suggested_questions(ledger: UsageLedger) -> None:
    app = build_app([document("unused")], ledger)
    chats = [b for b in app.blocks.values() if isinstance(b, gr.Chatbot)]

    assert [chat.examples for chat in chats] == [suggestions(ENTRY)]


def test_a_question_waits_for_the_models_still_loading(ledger: UsageLedger) -> None:
    pending: Future[Resources] = Future()
    doc = ChatDocument(ENTRY, CFG, BOOK, pending, FakeLLM("Eight weeks [1]."))
    assert not doc.ready()
    threading.Timer(0.05, lambda: pending.set_result(loaded(FakeLLM("x")).result())).start()

    history, _, _ = ask("When does build start?", doc, ledger)

    assert doc.ready()
    assert "Eight weeks" in history[1]["content"]


def test_a_failed_load_is_logged_before_anyone_asks(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="homerag")
    broken = CFG.model_copy(
        update={"embedding": CFG.embedding.model_copy(update={"strategy": "?"})}
    )

    with pytest.raises(KeyError):
        load_logged("Broken Book", INDEX, broken, object())  # type: ignore[arg-type]

    assert "Models for Broken Book failed to load" in caplog.text
