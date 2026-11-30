"""Local web chat over the pipeline (Gradio, ADR 0011). The only module that imports gradio.

No logic here: a question goes to `qa.answer()`, its citations to `qa.passages()`, and this
module only lays out what they return. A visitor's own question is answered without being
written to the on-disk LLM cache, so it is kept nowhere; the document's suggested questions
are the author's text and stay cached, so asking one again costs nothing. Before answering,
`limits.UsageLedger` says whether the demo's budget and the visitor's limits allow the
question (ADR 0013). Each citation can
be checked at two depths: in the chat, the cited chunk opens in place (what the model read);
in the source panel, the whole section is shown with that chunk marked. The page opens before
the embedding model has loaded: only the first question waits for it (ADR 0014).
"""

import logging
import time
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from html import escape
from typing import Any

import gradio as gr
from gradio.components.chatbot import ExampleMessage

from homerag.config import DocumentEntry, ExperimentConfig, Settings, load_experiment
from homerag.index import VectorIndex, open_index
from homerag.ingest import load_book
from homerag.limits import UsageLedger
from homerag.llm import LLM, LLMUnavailableError, anthropic_llm, cached
from homerag.models import Answer, Book, Passage
from homerag.qa import Resources, answer, format_citation, format_usage, load_models, passages

# Gradio's chat history: a list of message dicts ({"role", "content", "metadata"}), as the
# browser sends it back. Its shape is Gradio's, so it is not typed further here.
History = list[dict[str, Any]]

logger = logging.getLogger(__name__)

# The API did not answer (down, out of credit, over the console's spend limit): the reader
# learns it is not their question's fault, with no detail of the account.
UNAVAILABLE = "The demo cannot answer right now. Please try again later."

# Shown while the first question waits for the models (after a restart or the host's sleep).
WARMING_UP = "The demo is starting up: this first answer takes a little longer."

EMPTY_PANEL = (
    '<div class="source-empty">Ask a question: the sections the answer cites open here, '
    "with the passage the model read highlighted.</div>"
)

# Narrower than this, Gradio stacks the two columns: the source panel goes under the chat.
NARROW_PX = 720

# The page fills the window and never scrolls (Blocks(fill_height=True) makes it a flex
# column): in each column only the chat and the source panel grow, the menu, the question
# box and the source list keep their size, and long text scrolls inside the chat or the
# panel. Gradio gives every child of an equal-height row's column a share of the free space,
# hence the reset to `flex: 0 0 auto`. On a narrow screen the columns are stacked: the page
# scrolls: the chat column (header included) fills the window, the panel under it most of it.
CSS = f"""
#chat-column > *, #source-column > * {{ flex: 0 0 auto !important; }}
#chat-column > #chat-box, #source-column > #panel {{ flex: 1 1 0 !important; min-height: 0; }}
#chat-box, #chat-box > .styler {{ display: flex !important; flex-direction: column;
  flex: 1 1 0; min-height: 0; }}
#chat-box #chat {{ flex: 1 1 0 !important; min-height: 200px; height: auto !important;
  border: none !important; }}
/* The question box keeps its height (a flex child may shrink and clip the send button),
   with room around the text and the button. */
#chat-box > .styler > .form {{ flex: 0 0 auto !important; }}
#question {{ padding: 12px 14px !important; }}
#question .input-container {{ align-items: center !important; gap: 8px; }}
#question textarea {{ min-height: 36px; padding-top: 8px !important;
  padding-bottom: 8px !important; }}
#question .submit-button {{ flex: 0 0 auto; width: 36px; height: 36px; }}
/* Inside a group Gradio resets its children's borders: give the suggestions theirs back. */
#chat-box .example {{ border: 1px solid var(--border-color-primary) !important; }}
#panel, #panel > .html-container, #panel .prose {{ display: flex !important;
  flex-direction: column; flex: 1 1 0; min-height: 0; }}
.source-panel {{ white-space: pre-wrap; line-height: 1.6; overflow-y: auto;
  flex: 1 1 0; min-height: 120px; }}
.source-panel mark {{ background: rgba(250, 199, 117, 0.45); color: inherit; padding: 1px 0; }}
.source-title {{ font-weight: 600; margin-bottom: 4px; white-space: normal; }}
.source-meta, .source-empty {{ opacity: 0.7; font-size: 0.9em; white-space: normal; }}
@media (max-width: {NARROW_PX}px) {{
  #doc-header h3 {{ font-size: 1.05em; margin-bottom: 2px; }}
  #doc-header p {{ font-size: 0.85em; margin: 2px 0; }}
  #chat-column {{ height: calc(100dvh - 32px); }}
  #source-column {{ height: 85dvh; }}
}}
"""

# A long section would open at its top, far from the passage: scroll the panel to the mark.
SCROLL_TO_MARK = """() => setTimeout(() => {
  const panel = document.querySelector(".source-panel");
  const mark = panel && panel.querySelector("mark");
  if (mark) panel.scrollTop = mark.offsetTop - panel.offsetTop - 24;
}, 50)"""

# On a narrow screen the panel is below the chat: picking a source scrolls the page to it.
SCROLL_TO_PANEL = f"""() => {{
  if (window.innerWidth <= {NARROW_PX}) {{
    document.querySelector("#sources")?.scrollIntoView({{ behavior: "smooth", block: "start" }});
  }}
}}"""


@dataclass(frozen=True, slots=True)
class ChatDocument:
    """A document to chat with: what the reader is told, and what answering needs.

    `resources` may still be loading when the page opens; the first question waits for them.
    They answer the suggested questions and cache their answers. Every other question gets
    the same index and models with `visitor_llm`, whose cache is read but never written."""

    entry: DocumentEntry
    cfg: ExperimentConfig
    book: Book
    resources: Future[Resources]
    visitor_llm: LLM

    def ready(self) -> bool:
        """Whether a question can be answered without waiting for the models."""
        return self.resources.done()

    def resources_for(self, question: str) -> Resources:
        """The cached resources for a suggested question, the uncached ones for any other;
        until the models have loaded, this waits for them.

        Decided on the text, not on how it was sent, so a crafted request cannot get a
        visitor's question stored."""
        resources = self.resources.result()
        if question in self.entry.suggested_questions:
            return resources
        return replace(resources, llm=self.visitor_llm)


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
        not_stored = cached(anthropic_llm(settings.anthropic_api_key), store=False)
        documents.append(ChatDocument(entry, cfg, load_book(cfg.document), resources, not_stored))
    loader.shutdown(wait=False)  # the loads already submitted still run
    return documents


def load_logged(
    title: str, index: VectorIndex, cfg: ExperimentConfig, settings: Settings
) -> Resources:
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


def respond(
    question: str,
    history: History,
    document: ChatDocument,
    ledger: UsageLedger,
    ip: str,
) -> tuple[History, list[str], dict[str, str]]:
    """Answer one question within the limits: the chat with the new turn, the source labels,
    their panels. A refused question gets the reason instead, and costs nothing."""
    question = question.strip()
    if not question:
        return history, [], {}
    now = datetime.now(UTC)
    refusal = ledger.admit(ip, question, now)
    if refusal:
        refused = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": refusal.message},
        ]
        return [*history, *refused], [], {}
    try:
        result = answer(question, document.resources_for(question), document.cfg)
    except LLMUnavailableError:
        logger.exception("no answer for a chat question")
        unavailable = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": UNAVAILABLE},
        ]
        return [*history, *unavailable], [], {}
    paid = result.usage.cost_usd if result.usage and not result.usage.cached else 0.0
    ledger.record(paid, now)
    panels = {
        format_citation(p.citation): source_panel(p, document.entry)
        for p in passages(result, document.book)
    }
    return [*history, *chat_messages(result)], list(panels), panels


def chat_messages(result: Answer) -> History:
    """The question, the answer with its cost, then each cited chunk as a collapsed message."""
    text = result.text
    if result.usage:
        text += f"\n\n<sub>{format_usage(result.usage)}</sub>"
    messages: History = [
        {"role": "user", "content": result.question},
        {"role": "assistant", "content": text},
    ]
    cited = sorted({c.source for c in result.citations})
    for n in cited:
        chunk = result.retrieved[n - 1].chunk
        sections = "; ".join(" > ".join(s.path) for s in chunk.sections)
        page = f", p. {chunk.page}" if chunk.page else ""
        messages.append(
            {
                "role": "assistant",
                "content": chunk.text,
                "metadata": {"title": f"[{n}] {sections}{page}", "status": "done"},
            }
        )
    return messages


def source_panel(passage: Passage, entry: DocumentEntry) -> str:
    """One cited section as HTML: its path and pages, its text with the read part marked."""
    c = passage.citation
    page = f"Page {escape(c.page)} · " if c.page else ""
    return (
        f'<div class="source-title">{escape(" > ".join(c.section_path))}</div>'
        f'<div class="source-meta">{page}highlighted: the passage the model read as '
        f"source [{c.source}]</div>"
        f'<div class="source-panel">{escape(passage.before)}<mark>{escape(passage.read)}</mark>'
        f"{escape(passage.after)}</div>"
        f'<div class="source-meta">From <a href="{escape(entry.url)}" target="_blank">'
        f"{escape(entry.title)}</a>, {escape(entry.author)}, "
        f'<a href="{escape(entry.license_url)}" target="_blank">{escape(entry.license)}</a>.'
        "</div>"
    )


def header(entry: DocumentEntry) -> str:
    """Markdown above the chat: the document, its author and license, a link to read it."""
    return (
        f"### {entry.title}\n"
        f"{entry.author} · [{entry.license}]({entry.license_url}) · "
        f"[Read the book online]({entry.url})\n\n"
        "Answers come only from this document, in English, with numbered sources: open a "
        "source to check the answer against the text. Not medical advice. Your questions are "
        "used only to answer them, and the demo has a daily budget."
    )


def suggestions(entry: DocumentEntry) -> list[ExampleMessage]:
    """The document's suggested questions, shown in the empty chat: a click asks one."""
    return [{"text": question} for question in entry.suggested_questions]


def pick_source(label: str | None, panels: dict[str, str]) -> str:
    """The panel of the source the reader picked, or the empty panel."""
    return panels.get(label or "", EMPTY_PANEL)


def build_app(documents: Sequence[ChatDocument], ledger: UsageLedger) -> gr.Blocks:
    """The page: document, chat and menu on the left, the cited section on the right.

    Every event is private (no API docs, not callable by Gradio's client libraries), and the
    limits are checked inside the handler anyway, so a direct HTTP call meets them too."""
    by_title = {d.entry.title: d for d in documents}
    first = documents[0]
    app = gr.Blocks(title="homerag", analytics_enabled=False, fill_height=True)
    with app:
        with gr.Row(scale=1, equal_height=True, elem_id="main-row"):
            # min_width decides when the columns stack: both fit side by side from NARROW_PX.
            # The header is in the chat column, so on a phone the whole column fits the screen.
            with gr.Column(scale=3, min_width=340, elem_id="chat-column"):
                top = gr.Markdown(header(first.entry), elem_id="doc-header")
                # One box for the conversation and the question; the menu in its own box.
                with gr.Group(elem_id="chat-box"):
                    chat = gr.Chatbot(
                        label="Chat",
                        buttons=["copy"],
                        elem_id="chat",
                        scale=1,
                        examples=suggestions(first.entry),
                    )
                    box = gr.Textbox(
                        placeholder="Ask a question about the document, in English",
                        show_label=False,
                        submit_btn=True,
                        elem_id="question",
                    )
                menu = gr.Dropdown(list(by_title), value=first.entry.title, label="Document")
            with gr.Column(scale=2, min_width=300, elem_id="source-column"):
                sources = gr.Radio([], label="Sources of the last answer", elem_id="sources")
                panel = gr.HTML(EMPTY_PANEL, elem_id="panel")
        panels = gr.State({})

        # Handlers return one Gradio update per output: values or components, hence Any.
        def ask(
            question: str, history: History, title: str, request: gr.Request
        ) -> tuple[Any, ...]:
            ip = request.client.host if request.client else "unknown"
            document = by_title[title]
            if not document.ready():
                gr.Info(WARMING_UP)
            history, labels, found = respond(question, history, document, ledger, ip)
            first_label = labels[0] if labels else None
            shown = found[first_label] if first_label else EMPTY_PANEL
            return history, gr.Radio(labels, value=first_label), shown, found, ""

        def ask_suggested(
            picked: gr.SelectData, history: History, title: str, request: gr.Request
        ) -> tuple[Any, ...]:
            return ask(picked.value["text"], history, title, request)

        def switch(title: str) -> tuple[Any, ...]:
            entry = by_title[title].entry
            chat_update = gr.Chatbot([], examples=suggestions(entry))
            return header(entry), chat_update, gr.Radio([], value=None), EMPTY_PANEL, {}

        answer_to = [chat, sources, panel, panels, box]
        private = "private"
        box.submit(ask, [box, chat, menu], answer_to, api_visibility=private)
        chat.example_select(ask_suggested, [chat, menu], answer_to, api_visibility=private)
        sources.input(pick_source, [sources, panels], panel, api_visibility=private)
        sources.input(None, js=SCROLL_TO_PANEL)
        menu.change(switch, menu, [top, chat, sources, panel, panels], api_visibility=private)
        panel.change(None, js=SCROLL_TO_MARK)
    app.queue(api_open=False)
    return app


def launch(documents: Sequence[ChatDocument], ledger: UsageLedger, port: int) -> None:
    """Serve the chat on this machine only (no public link), until Ctrl+C."""
    build_app(documents, ledger).launch(
        server_name="127.0.0.1",
        server_port=port,
        share=False,
        inbrowser=False,
        css=CSS,
        footer_links=["gradio", "settings"],  # no "Use via API" link
    )
