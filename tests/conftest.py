"""Shared fixtures. All book content here is synthetic: never use text from the real book."""

import json
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from ebooklib import epub

from homerag.chunking import BLOCK_SEPARATOR
from homerag.config import (
    DocumentEntry,
    ExperimentConfig,
    LanguageGateConfig,
    LimitsConfig,
    load_experiment,
)
from homerag.demo.limits import UsageLedger
from homerag.embedding import Vectors
from homerag.eval.dataset import GoldenQuestion
from homerag.index import INDEX_ROOT, VectorIndex, index_dir
from homerag.ingest import html_to_blocks, save_book
from homerag.interfaces.chat.documents import ChatDocument
from homerag.language import build_detector
from homerag.llm import Completion, LLMRequest
from homerag.models import Block, Book, Chunk, Section, SectionRef, Usage
from homerag.qa import Resources

MakeEpub = Callable[[list[tuple[str, str]]], Path]


@pytest.fixture
def make_epub(tmp_path: Path) -> MakeEpub:
    """Build a minimal ePub from (file_name, body_html) chapters, in the given spine order."""

    def build(chapters: list[tuple[str, str]]) -> Path:
        book = epub.EpubBook()
        book.set_identifier("synthetic-book")
        book.set_title("Synthetic Training Book")
        book.set_language("en")

        items = []
        for file_name, body in chapters:
            item = epub.EpubHtml(title=file_name, file_name=file_name, lang="en")
            item.content = f"<html><body>{body}</body></html>"
            book.add_item(item)
            items.append(item)

        book.toc = items
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = ["nav", *items]

        path = tmp_path / "book.epub"
        epub.write_epub(str(path), book)
        return path

    return build


SOURCE = "ch01.xhtml"


def blocks_of(html: str) -> list[Block]:
    """Blocks of a synthetic document body, as the loader converts one file."""
    return html_to_blocks(f"<html><body>{html}</body></html>", source=SOURCE)


def page_marker(label: str) -> str:
    """An EPUB printed-page marker, as publishers write it."""
    return f'<span epub:type="pagebreak" id="page_{label}" aria-label=" page {label}. "></span>'


# --- fakes for the pipeline: passed as parameters, never monkeypatched -------------------

Reply = Callable[[LLMRequest], Completion]


class FakeLLM:
    """Stands in for `llm.LLM`: records every request and answers with `reply`.

    `reply` is either a fixed text, answered with `stop_reason` and a small usage costing
    `cost_usd`, or a function from the request to a whole `Completion`, for tests that
    answer different requests differently.
    """

    def __init__(
        self, reply: str | Reply, stop_reason: str = "end_turn", cost_usd: float = 0.0004
    ) -> None:
        self.reply, self.stop_reason, self.cost_usd = reply, stop_reason, cost_usd
        self.requests: list[LLMRequest] = []

    def __call__(self, request: LLMRequest) -> Completion:
        self.requests.append(request)
        if callable(self.reply):
            return self.reply(request)
        usage = Usage(request.model, 100, 20, self.cost_usd)
        return Completion(self.reply, self.stop_reason, usage)


def embed_on_first_axis(texts: list[str]) -> Vectors:
    """A fake embedder: every text points along the first axis of a 2-d index."""
    return np.array([[1.0, 0.0]] * len(texts), dtype=np.float32)


def fake_resources(index: VectorIndex, llm: FakeLLM, gate: LanguageGateConfig) -> Resources:
    """What `qa.answer` needs: a real language gate, the fake embedder and the given LLM."""
    return Resources(index, embed_on_first_axis, build_detector(gate), llm)


# --- the chat's limits, as the environment gives them (made-up values) -------------------

LIMIT_VARIABLES = {
    "HOMERAG_DAILY_BUDGET_USD": "1.5",
    "HOMERAG_TOTAL_BUDGET_USD": "4",
    "HOMERAG_ENDS_ON": "2027-01-31",
    "HOMERAG_VISITOR_QUESTIONS_PER_DAY": "7",
    "HOMERAG_MAX_QUESTION_CHARS": "300",
}


@pytest.fixture
def limits_env(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Every limit variable set, to valid made-up values; a test may change one after."""
    for name, value in LIMIT_VARIABLES.items():
        monkeypatch.setenv(name, value)
    return LIMIT_VARIABLES


@pytest.fixture
def no_limits_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No limit variable, and no `.env` to read them from (the test runs in `tmp_path`)."""
    monkeypatch.chdir(tmp_path)
    for name in LIMIT_VARIABLES:
        monkeypatch.delenv(name, raising=False)


# --- a synthetic golden set for the eval tests ------------------------------------------


def golden_question(qid: str, category: str, *sections: str, **extra: str) -> GoldenQuestion:
    """A valid golden question; a `non_english` one is in Italian, with no reference answer."""
    fields: dict[str, object] = {
        "id": qid,
        "question": f"question {qid}",
        "category": category,
        "relevant_section_ids": sections,
        "reference_answer": "a paraphrase",
        **extra,
    }
    if category == "non_english":
        fields.update(language="it", reference_answer=None)
    return GoldenQuestion.model_validate(fields)


GOLDEN_QUESTIONS = [
    golden_question("q-001", "factual", "base"),
    golden_question("q-002", "follow_up", "base", previous_id="q-001"),
    golden_question("q-003", "out_of_scope"),
    golden_question("q-004", "non_english"),
]

# Two chunks; embed_on_first_axis points every question at the "base" chunk.
EVAL_INDEX = VectorIndex(
    (
        Chunk("base#1", (SectionRef("base", ("Base",)),), "synthetic chunk text", "1"),
        Chunk(
            "swim#1",
            (SectionRef("swim", ("Swim",)), SectionRef("bike", ("Bike",))),
            "other synthetic text",
            "2",
        ),
    ),
    np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
)

VERDICT = {"reasoning": "ok", "correctness": "partial", "faithful": True, "declined": False}


def answer_or_verdict(request: LLMRequest) -> Completion:
    """A `FakeLLM` reply: a cited sentence for an answer (cached, $0.01), the `VERDICT` for a
    judge request ($0.02)."""
    if request.output_schema is not None:
        return Completion(json.dumps(VERDICT), "end_turn", Usage(request.model, 50, 30, 0.02))
    return Completion(
        "A synthetic answer for this test [1].",
        "end_turn",
        Usage(request.model, 100, 20, 0.01, latency_s=1.5, cached=True),
    )


# --- a synthetic document for the web chat -----------------------------------------------

CHAT_CFG = load_experiment(Path("configs/experiments/baseline.yaml"))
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
    max_question_chars=100,
)
IP = "203.0.113.7"


def chat_document(
    reply: str, llm: FakeLLM | None = None, visitor_llm: FakeLLM | None = None
) -> ChatDocument:
    """A loaded document whose suggested and free questions share one fake LLM, unless told
    apart."""
    llm = llm or FakeLLM(reply)
    return ChatDocument(ENTRY, CHAT_CFG, BOOK, loaded(llm, visitor_llm))


def loaded(llm: FakeLLM, visitor_llm: FakeLLM | None = None) -> Future[tuple[Resources, Resources]]:
    """A chat document's resources (stored, read-only) whose loading has already finished:
    `llm` for the suggested questions, `visitor_llm` (or `llm`) for the others, no caches."""
    stored = fake_resources(INDEX, llm, CHAT_CFG.language_gate)
    future: Future[tuple[Resources, Resources]] = Future()
    future.set_result((stored, replace(stored, llm=visitor_llm or llm)))
    return future


@pytest.fixture
def ledger(tmp_path: Path) -> UsageLedger:
    """The chat's usage ledger, empty, under LIMITS."""
    return UsageLedger(tmp_path / "ledger.json", LIMITS)


# --- a synthetic project for the hosted demo's files -------------------------------------

CURATED = Path("configs/experiments/curated.yaml")


@pytest.fixture
def space_project(tmp_path: Path) -> Path:
    """A project folder with code, one curated document (book.json and index), and the
    reference book's files beside it: its book.json and index, an ePub, an LLM cache.
    Every file is synthetic."""
    root = tmp_path / "project"
    synthetic = (
        "src/homerag/qa.py",
        "src/homerag/prompts/answer_v1.md",
        "pyproject.toml",
        "space/README.md",
        "space/app.py",
    )
    for path in synthetic:
        write(root / path, "synthetic")
    write(root / "src/homerag/__pycache__/qa.cpython-312.pyc", "bytecode")
    write(root / "uv.lock", "synthetic")
    baseline = Path("configs/experiments/baseline.yaml").read_text(encoding="utf-8")
    write(root / "configs/experiments/baseline.yaml", baseline)
    curated_document = "data/processed/curated/book.json"
    write(root / CURATED, baseline.replace("data/processed/book.json", curated_document))
    write(root / "configs/documents.yaml", f"documents:\n  - {documents_entry()}\n")
    book_with_index(root, Path(curated_document), "curated.epub", load_experiment(root / CURATED))
    book_with_index(root, Path("data/processed/book.json"), "reference.epub", CHAT_CFG)
    write(root / "data/raw/reference.epub", "synthetic")
    write(root / "data/cache/llm/answer.json", "synthetic")
    return root


def documents_entry(config: Path = CURATED) -> str:
    """One entry of configs/documents.yaml, as flow-style YAML."""
    return (
        "{title: Curated Book, author: A. Author, url: 'https://example.org/curated', "
        "license: CC BY 4.0, license_url: 'https://creativecommons.org/licenses/by/4.0/', "
        f"config: {config.as_posix()}}}"
    )


def book_with_index(root: Path, document: Path, source: str, cfg: ExperimentConfig) -> None:
    """A synthetic book.json at `document` and two index files where `cfg` expects them."""
    book = Book(source, BOOK.sections)
    (root / document).parent.mkdir(parents=True, exist_ok=True)
    save_book(book, root / document)
    folder = root / index_dir(book, cfg, INDEX_ROOT)
    write(folder / "chunks.json", "[]")
    write(folder / "vectors.npy", "synthetic")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
