"""The page's layout and events, built without a browser or a server."""

import gradio as gr

from homerag.demo.limits import UsageLedger
from homerag.interfaces.chat.page import build_app, suggestions
from tests.conftest import ENTRY, chat_document


def test_build_app_lays_out_the_page(ledger: UsageLedger) -> None:
    assert isinstance(build_app([chat_document("unused")], ledger), gr.Blocks)


def test_no_event_of_the_page_is_open_to_api_clients(ledger: UsageLedger) -> None:
    app = build_app([chat_document("unused")], ledger)

    assert {dep.api_visibility for dep in app.fns.values()} == {"private"}


def test_suggested_questions_become_chat_examples() -> None:
    assert suggestions(ENTRY) == [
        {"text": "How long is the base period?"},
        {"text": "What comes after base?"},
    ]


def test_the_empty_chat_shows_the_suggested_questions(ledger: UsageLedger) -> None:
    app = build_app([chat_document("unused")], ledger)
    chats = [b for b in app.blocks.values() if isinstance(b, gr.Chatbot)]

    assert [chat.examples for chat in chats] == [suggestions(ENTRY)]
