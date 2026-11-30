"""The chat's documents: models loading in the background, questions waiting for them."""

import logging
import threading
from concurrent.futures import Future

import pytest

from homerag.interfaces.chat.documents import ChatDocument, load_logged
from homerag.qa import Resources
from tests.conftest import BOOK, CHAT_CFG, ENTRY, INDEX, QUESTION, FakeLLM, loaded


def test_a_question_waits_for_the_models_still_loading() -> None:
    pending: Future[Resources] = Future()
    doc = ChatDocument(ENTRY, CHAT_CFG, BOOK, pending, FakeLLM("visitor"))
    assert not doc.ready()
    ready = loaded(FakeLLM("suggested")).result()
    threading.Timer(0.05, lambda: pending.set_result(ready)).start()

    resources = doc.resources_for(QUESTION)

    assert doc.ready()
    assert resources is ready


def test_a_free_question_gets_the_llm_that_stores_nothing() -> None:
    visitor = FakeLLM("visitor")
    doc = ChatDocument(ENTRY, CHAT_CFG, BOOK, loaded(FakeLLM("suggested")), visitor)

    assert doc.resources_for(QUESTION).llm is not visitor  # a suggested question
    assert doc.resources_for("Something else entirely?").llm is visitor


def test_a_failed_load_is_logged_before_anyone_asks(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="homerag")
    broken = CHAT_CFG.model_copy(
        update={"embedding": CHAT_CFG.embedding.model_copy(update={"strategy": "?"})}
    )

    with pytest.raises(KeyError):
        load_logged("Broken Book", INDEX, broken, object())  # type: ignore[arg-type]

    assert "Models for Broken Book failed to load" in caplog.text
