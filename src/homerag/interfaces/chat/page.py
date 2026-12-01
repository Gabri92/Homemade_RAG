"""The Gradio page: document, chat and menu on the left, the cited section on the right.

It reads the page, calls `answers.respond` and lays out what comes back. The only module
of the project that imports gradio.
"""

import logging
from collections.abc import Sequence
from typing import Any

import gradio as gr
from gradio.components.chatbot import ExampleMessage

from homerag.config import DocumentEntry
from homerag.demo.limits import UsageLedger, visitor_address
from homerag.interfaces.chat.answers import (
    EMPTY_PANEL,
    History,
    header,
    pick_source,
    privacy_note,
    respond,
)
from homerag.interfaces.chat.documents import ChatDocument

logger = logging.getLogger(__name__)

# How many different X-Forwarded-For lengths are logged: enough to see the proxies in front of
# a host, too few for a visitor sending made-up headers to fill the log.
LOGGED_HOPS = 5

# Shown while the first question waits for the models (after a restart or the host's sleep).
WARMING_UP = "The demo is starting up: this first answer takes a little longer."

# Narrower than this, Gradio stacks the two columns: the source panel goes under the chat.
# Below 768 px Gradio's page is at most 640 px wide, too narrow for both columns' min_width.
NARROW_PX = 767

# The chat never gets shorter than this; its box adds room for the question box under it,
# so in a short window the page scrolls instead of the question box being cut off.
CHAT_MIN_PX = 200
QUESTION_BOX_PX = 80
# The source panel never gets shorter than this, however long the list of sources above it.
PANEL_MIN_PX = 200

# The page fills the window and scrolls only when it is too short for the chat
# (Blocks(fill_height=True) makes it a flex column): in each column only the chat and the
# source panel grow, the menu, the question box and the source list keep their size, and long
# text scrolls inside the chat or the panel. Gradio gives every child of an equal-height row's
# column a share of the free space, hence the reset to `flex: 0 0 auto`. On a narrow screen
# the columns are stacked: the page scrolls: the chat column (header included) fills at least
# the window, the panel under it most of it; a minimum height, not a height, so a column taller
# than the window pushes the next one down instead of overlapping it. Gradio's columns wrap:
# in a column too short for its children the last one would move to a new column on the right,
# out of the window, so they never wrap; the source list scrolls past a share of the window,
# so the panel keeps room.
CSS = f"""
#chat-column, #source-column {{ flex-wrap: nowrap !important; }}
#chat-column > *, #source-column > * {{ flex: 0 0 auto !important; }}
#chat-column > #chat-box, #source-column > #panel {{ flex: 1 1 0 !important; min-height: 0; }}
#chat-column > #chat-box {{ min-height: {CHAT_MIN_PX + QUESTION_BOX_PX}px !important; }}
#source-column > #panel {{ min-height: {PANEL_MIN_PX}px !important; }}
#sources {{ max-height: 40dvh; overflow-y: auto; }}
#chat-box, #chat-box > .styler {{ display: flex !important; flex-direction: column;
  flex: 1 1 0; min-height: 0; }}
#chat-box #chat {{ flex: 1 1 0 !important; min-height: {CHAT_MIN_PX}px; height: auto !important;
  border: none !important; }}
/* The question box keeps its height (a flex child may shrink and clip the send button),
   with room around the text and the button. */
#chat-box > .styler > .form {{ flex: 0 0 auto !important; }}
#question {{ padding: 12px 14px !important; }}
#question .input-container {{ align-items: center !important; gap: 8px; }}
#question textarea {{ min-height: 36px; padding-top: 8px !important;
  padding-bottom: 8px !important; }}
#question .submit-button {{ flex: 0 0 auto; width: 36px; height: 36px; }}
#privacy-note {{ flex: 0 0 auto !important; font-size: 0.8em; opacity: 0.7;
  text-align: center; }}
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
  #chat-column {{ height: auto !important; min-height: calc(100dvh - 32px); }}
  #source-column {{ height: auto !important; min-height: 85dvh; }}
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


def suggestions(entry: DocumentEntry) -> list[ExampleMessage]:
    """The document's suggested questions, shown in the empty chat: a click asks one."""
    return [{"text": question} for question in entry.suggested_questions]


def build_app(
    documents: Sequence[ChatDocument], ledger: UsageLedger, privacy_url: str | None = None
) -> gr.Blocks:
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
        # Under both columns, so it stays at the bottom also when they are stacked.
        gr.HTML(privacy_note(privacy_url), elem_id="privacy-note")
        panels = gr.State({})

        hops_seen: set[int] = set()

        def visitor(request: gr.Request) -> str:
            forwarded = request.headers.get("x-forwarded-for")
            hops = forwarded.count(",") + 1 if forwarded else 0
            if hops not in hops_seen and len(hops_seen) < LOGGED_HOPS:
                hops_seen.add(hops)  # the count only, never an address: to set trusted_proxies
                logger.info("A question came with %d X-Forwarded-For entries", hops)
            peer = request.client.host if request.client else None
            return visitor_address(peer, forwarded, ledger.cfg.trusted_proxies)

        # Handlers return one Gradio update per output: values or components, hence Any.
        def ask(
            question: str, history: History, title: str, request: gr.Request
        ) -> tuple[Any, ...]:
            ip = visitor(request)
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


def launch(
    documents: Sequence[ChatDocument],
    ledger: UsageLedger,
    host: str,
    port: int,
    privacy_url: str | None = None,
) -> None:
    """Serve the chat on `host` (127.0.0.1: this machine only; 0.0.0.0 on a host, behind its
    proxy), with no public link of Gradio's own, until Ctrl+C."""
    build_app(documents, ledger, privacy_url).launch(
        server_name=host,
        server_port=port,
        share=False,
        inbrowser=False,
        css=CSS,
        footer_links=["gradio", "settings"],  # no "Use via API" link
    )
