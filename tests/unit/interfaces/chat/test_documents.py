"""The chat's documents: models loading in the background, questions waiting for them."""

import logging
import threading
from concurrent.futures import Future
from pathlib import Path

import pytest

from homerag.embedding import CACHE_ROOT as EMBEDDING_CACHE
from homerag.interfaces.chat.documents import ChatDocument, load_logged
from homerag.llm import CACHE_ROOT as LLM_CACHE
from homerag.qa import Resources, answer, with_caches
from tests.conftest import (
    BOOK,
    CHAT_CFG,
    ENTRY,
    INDEX,
    QUESTION,
    FakeLLM,
    embed_on_first_axis,
    loaded,
)


def test_a_question_waits_for_the_models_still_loading() -> None:
    pending: Future[tuple[Resources, Resources]] = Future()
    doc = ChatDocument(ENTRY, CHAT_CFG, BOOK, pending)
    assert not doc.ready()
    ready = loaded(FakeLLM("suggested")).result()
    threading.Timer(0.05, lambda: pending.set_result(ready)).start()

    resources = doc.resources_for(QUESTION)

    assert doc.ready()
    assert resources is ready[0]


def test_a_free_question_gets_the_llm_that_stores_nothing() -> None:
    visitor = FakeLLM("visitor")
    doc = ChatDocument(ENTRY, CHAT_CFG, BOOK, loaded(FakeLLM("suggested"), visitor))

    assert doc.resources_for(QUESTION).llm is not visitor  # a suggested question
    assert doc.resources_for("Something else entirely?").llm is visitor


def test_a_free_question_leaves_nothing_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)  # both caches live under data/cache/, relative to the cwd
    ready: Future[tuple[Resources, Resources]] = Future()
    ready.set_result(with_caches(INDEX, CHAT_CFG, embed_on_first_axis, FakeLLM("Eight [1].")))
    doc = ChatDocument(ENTRY, CHAT_CFG, BOOK, ready)
    free = "How long does the synthetic base last?"

    answer(free, doc.resources_for(free), CHAT_CFG)

    assert not list(EMBEDDING_CACHE.glob("*.npy"))
    assert not list(LLM_CACHE.glob("*.json"))

    answer(QUESTION, doc.resources_for(QUESTION), CHAT_CFG)  # a suggested one stays cached

    assert len(list(EMBEDDING_CACHE.glob("*.npy"))) == 1
    assert len(list(LLM_CACHE.glob("*.json"))) == 1


def test_a_failed_load_is_logged_before_anyone_asks(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="homerag")
    broken = CHAT_CFG.model_copy(
        update={"embedding": CHAT_CFG.embedding.model_copy(update={"strategy": "?"})}
    )

    with pytest.raises(KeyError):
        load_logged("Broken Book", INDEX, broken, object())  # type: ignore[arg-type]

    assert "Models for Broken Book failed to load" in caplog.text
