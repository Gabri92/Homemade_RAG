"""The documents the chat offers: opened at start, their models loaded in the background.

Each document's config, index and book open before the page does, so a missing or stale file
stops the start. The embedding model takes seconds to load, so it loads in a background thread
and the page opens at once: only the first question waits for it (ADR 0014). A visitor's own
question is answered without being written to the on-disk caches (embeddings and LLM answers),
so it is kept nowhere; the document's suggested questions are the author's text and stay
cached.
"""

import logging
import time
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass

from homerag.config import DocumentEntry, ExperimentConfig, Settings, load_experiment
from homerag.index import VectorIndex, open_index
from homerag.ingest import load_book
from homerag.models import Book
from homerag.qa import Resources, load_models

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ChatDocument:
    """A document to chat with: what the reader is told, and what answering needs.

    `resources` may still be loading when the page opens; the first question waits for them.
    They come in two views of the same models (`qa.with_caches`): the stored one answers the
    suggested questions and caches their embeddings and answers; every other question gets
    the read-only one, whose caches are read but never written."""

    entry: DocumentEntry
    cfg: ExperimentConfig
    book: Book
    resources: Future[tuple[Resources, Resources]]

    def ready(self) -> bool:
        """Whether a question can be answered without waiting for the models."""
        return self.resources.done()

    def resources_for(self, question: str) -> Resources:
        """The cached resources for a suggested question, the uncached ones for any other;
        until the models have loaded, this waits for them.

        Decided on the text, not on how it was sent, so a crafted request cannot get a
        visitor's question stored."""
        stored, read_only = self.resources.result()
        return stored if question in self.entry.suggested_questions else read_only


def open_documents(entries: Sequence[DocumentEntry], settings: Settings) -> list[ChatDocument]:
    """Open every document's config, index and book now, so a missing file stops the start,
    and load the models in the background, one document after the other, so the page opens
    at once."""
    loader = ThreadPoolExecutor(max_workers=1, thread_name_prefix="load-models")
    documents = []
    for entry in entries:
        cfg = load_experiment(entry.config)
        index = open_index(cfg)
        resources = loader.submit(load_logged, entry.title, index, cfg, settings)
        documents.append(ChatDocument(entry, cfg, load_book(cfg.document), resources))
    loader.shutdown(wait=False)  # the loads already submitted still run
    return documents


def load_logged(
    title: str, index: VectorIndex, cfg: ExperimentConfig, settings: Settings
) -> tuple[Resources, Resources]:
    """Load one document's models and log how long it took (the models' part of a cold
    start), or why it failed: nobody may ask a question to bring the error up."""
    start = time.perf_counter()
    try:
        resources = load_models(index, cfg, settings)
    except Exception:
        logger.exception("Models for %s failed to load", title)
        raise
    logger.info("Models for %s ready in %.1f s", title, time.perf_counter() - start)
    return resources
