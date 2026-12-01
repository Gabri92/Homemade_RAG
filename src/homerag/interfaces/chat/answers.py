"""One question answered within the limits, laid out as chat messages and source panels.

Before answering, `limits.UsageLedger` says whether the demo's budget and the visitor's limits
allow the question (ADR 0013). Each citation can be checked at two depths: in the chat, the
cited chunk opens in place (what the model read); in the source panel, the whole section is
shown with that chunk marked. Plain Markdown and HTML: nothing here needs gradio.
"""

import logging
from datetime import UTC, datetime
from html import escape
from typing import Any

from homerag.config import DocumentEntry
from homerag.demo.limits import UsageLedger
from homerag.interfaces.chat.documents import ChatDocument
from homerag.llm import LLMUnavailableError
from homerag.models import Answer, Passage
from homerag.qa import answer, format_citation, format_usage, passages

# Gradio's chat history: a list of message dicts ({"role", "content", "metadata"}), as the
# browser sends it back. Its shape is Gradio's, so it is not typed further here.
History = list[dict[str, Any]]

logger = logging.getLogger(__name__)

# The API did not answer (down, out of credit, over the console's spend limit): the reader
# learns it is not their question's fault, with no detail of the account.
UNAVAILABLE = "The demo cannot answer right now. Please try again later."

EMPTY_PANEL = (
    '<div class="source-empty">Ask a question: the sections the answer cites open here, '
    "with the passage the model read highlighted.</div>"
)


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


def privacy_note(privacy_url: str | None) -> str:
    """The line at the bottom of the page: no personal data, and a link to the privacy notice
    when the page has one (the Space's README; none on this machine)."""
    note = "Please do not enter personal or health data."
    if privacy_url:
        note += f' <a href="{escape(privacy_url)}" target="_blank" rel="noopener">Privacy</a>'
    return note


def pick_source(label: str | None, panels: dict[str, str]) -> str:
    """The panel of the source the reader picked, or the empty panel."""
    return panels.get(label or "", EMPTY_PANEL)
