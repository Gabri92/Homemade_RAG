"""Local web chat over the pipeline (Gradio, ADR 0011): the only package that imports gradio.

No logic here: a question goes to `qa.answer()`, its citations to `qa.passages()`, and this
package only lays out what they return. Three modules, each changing for its own reason:

- `documents`: the documents offered, opened at start; their models load in the background,
  so the page opens at once and only the first question waits (ADR 0014);
- `answers`: one question within the limits (ADR 0013), laid out as chat messages and
  source panels, in plain HTML and Markdown;
- `page`: the Gradio page, its style and its events (the only module that imports gradio).

Nothing is re-exported here: importing `documents` or `answers` does not load gradio, which
takes seconds to import.
"""
