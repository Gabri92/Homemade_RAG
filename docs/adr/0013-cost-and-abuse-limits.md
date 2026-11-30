# ADR 0013 — Cost and abuse limits for the shared demo

- **Date:** 2026-11-30
- **Status:** accepted

## Context
Phase 4a, step 4. The web chat (ADR 0011) is going to be reachable by anyone with a link, with no account. The author pays for every question. One answer from the current configuration costs about $0.015–0.02 (Sonnet 5.5, about 5,000 input and 500 output tokens). That is cheap for a person, but a script can ask a thousand questions in a few minutes.

What the limits must do:
- **cap the spend per day**, so a burst of visitors (or a script) costs at most one day's budget;
- **cap the spend in total**, with no reset, so the demo can run for a fixed budget (or until a set date) and then stop by itself;
- **share the budget fairly** between visitors, knowing that without accounts a visitor cannot be identified reliably;
- **tell the visitor plainly** why a question was not answered and when it can be asked again;
- **cover Gradio's HTTP API**, which is reachable next to the page (ADR 0011, Consequences);
- **leave counters that the usage metrics of step 5 can extend**, without storing questions or IP addresses.

## Decision
A new core module, `limits.py`, asked by the chat before each question and told the cost after it.

- **Global limits, checked first:**
  - a daily budget in USD that resets at 00:00 UTC;
  - a total budget in USD that never resets;
  - an optional last day.

  When the total budget is used up or the last day has passed, the demo answers "This demo has ended" until the author changes the values.
- **Per-visitor limits:** questions per UTC day, questions per minute (removed, see the update below), and the longest question accepted (a long question costs input tokens). Without accounts these can be bypassed by changing IP address, so they share the budget fairly, while the global budget is the real ceiling.
- **The values live outside the repository**, like the API key. They are environment variables read by `pydantic-settings` (`config.LimitsConfig`): `HOMERAG_DAILY_BUDGET_USD`, `HOMERAG_TOTAL_BUDGET_USD`, `HOMERAG_ENDS_ON` (optional, a date), `HOMERAG_VISITOR_QUESTIONS_PER_DAY`, `HOMERAG_MAX_QUESTION_CHARS`. They go in `.env` locally and in the host's secret store online. `homerag chat` refuses to start if one is missing, instead of running without limits.
- **Messages never quote a limit or an amount.** They say which kind of limit was reached and when it resets ("at 00:00 UTC, in 2 h 30 min"). A refused question costs nothing and does not count against the visitor.
- **What is stored:**
  - *On disk*, in `data/usage/ledger.json`: the global spend, in total and per UTC day (cost and number of answered questions), with a `schema_version`. It survives a restart, so the total budget is real. It is written to a temporary file and then renamed, so a crash never leaves half a file.
  - *In memory only*, per visitor: the times of today's questions. The key is a hash of the IP with a random salt that changes every day and is never written. No IP and no question text is stored, and yesterday's keys cannot be linked to today's.
- **Cost recorded:** `usage.cost_usd` of the answer, or 0 when the answer came from the on-disk cache. A message stopped by the language gate costs nothing, but it counts against the visitor.
- **Gradio's API:** every event of the page has `api_visibility="private"`. It does not appear in the API docs, and Gradio's client libraries cannot call it. The queue has `api_open=False`, and the footer has no "Use via API" link. The limits are checked inside the handler, so a hand-written HTTP call to the queue meets the same limits as the page.
- **The last safety net stays outside the code:** a spending limit on the demo's API key in the Anthropic console, set by the author.
- **Step 5 builds on this:** the usage metrics add fields to the same ledger file (per document, refusals per limit, latency) and count visitors per day with the same daily-salted key.

## Alternatives considered
- **Values in a committed YAML file** (like `configs/documents.yaml`): simple and reviewable, but it publishes the exact ceilings of a public demo. Knowing them does not help anyone get around them, but there is no reason to publish them either, and the host needs them as secrets anyway.
- **A gitignored YAML file:** it would not reach the host from git; environment variables are what hosting platforms provide.
- **Per-visitor limits only:** they can be bypassed by changing IP address, so without a global budget a script could spend without bound.
- **Gradio's queue limits only** (`concurrency_limit`, `max_size`): they bound how many questions run at once, not how many are asked or what they cost.
- **An external rate limiter or a reverse proxy:** it would protect the HTTP layer, but it does not know the cost of an answer. It may still come with hosting.
- **Turning Gradio's API off completely:** the page itself talks to the server through the same queue, so it cannot be removed. Limiting it inside the handler covers it.

## Consequences
- The daily budget can be exceeded slightly. A question is checked before it is answered and its cost is added after, so the questions already running when the budget runs out still finish (a few cents).
- The ledger needs a disk that persists across restarts. On a host with an ephemeral disk the total budget would restart from zero, so hosting (step 6) must provide persistent storage or rely on the console spending limit.
- Behind a reverse proxy the client address is the proxy's. Hosting must read the visitor's address from the proxy's header, or every visitor shares one limit.
- The ledger stores no question, but the on-disk LLM cache (`data/cache/llm/`) keys each answer by the whole request, question text included. Before the public link (step 6), visitors' questions must not be cached, or the cache must be emptied on a short schedule, so that "used only to answer them" stays true.
- *Update 2026-11-30:* the two points above are handled in code. The chat writes the LLM cache only for the document's suggested questions, and reads it for all; the ledger's path can come from `HOMERAG_LEDGER`, and the chat prints the total spent so far when it starts.
- *Update 2026-11-30:* the embedding cache had the same gap. `data/cache/embeddings/` holds one file per text, named by a hash of the model and the text, with the text's vector: a free question left both on disk. The chat now embeds a free question through a cache it reads but never writes (`embedding.cached(..., store=False)`, the same rule as the LLM cache), built over the same loaded model by `qa.with_caches`. The suggested questions stay cached; indexing, the CLI and the eval runs are unchanged.
- *Update 2026-11-30:* behind a proxy the visitor's address comes from X-Forwarded-For. `HOMERAG_TRUSTED_PROXIES` (default 0) says how many proxies in front of the chat append to it; only their entries, counted from the right, are trusted, so a visitor cannot pick an address by sending the header. With 0 the header is ignored. The chat logs how many entries the header has (never an address), to set the value on a new host.
- *Update 2026-11-30:* the per-minute limit is removed, by the author's choice: a visitor can ask several questions in a row, as in a real conversation. A burst of questions is still capped by the visitor's daily limit and the global daily budget. `HOMERAG_VISITOR_QUESTIONS_PER_MINUTE` is no longer read; left in an environment, it is ignored.
- `homerag chat` now needs the `HOMERAG_*` variables even on this machine. Generous values can be set locally.
