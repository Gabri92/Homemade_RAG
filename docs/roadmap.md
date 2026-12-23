# Practical roadmap — from the book to an evaluated Q&A

Guiding principle: **eval-driven development**. First build the way to measure, then optimize.
Each phase has a concrete deliverable and a learning goal.

**Order of the remaining phases** (chosen by the author, 2026-12-23): 5 → 6 → 7 → 4b → 8, with Phase 8 optional. The pipeline is optimized and compared with the external baselines on the curated demo that is already online; uploads (4b) come after them.

---

## Phase 0 — Project setup ✅ (v0.1.0)

- Initialize the project with `uv`, folder layout as in `docs/steering/structure.md`.
- Tooling: `ruff` (lint + format), `mypy --strict`, `pytest`, `pre-commit`.
- `git init` + a `.gitignore` that excludes `data/` and `eval/runs/`.
- Environment variables in `.env` (never committed): `ANTHROPIC_API_KEY`.

**Deliverable:** `uv run pytest` passes on an empty test; lint and type check green.

---

## Phase 1 — Ingestion and inspection ✅ (v0.2.0)

> Status at closing: ePub Loader, Cleaner, Structurer → `book.json`, `dump`/`ingest`/`inspect`, tests on the real book. Problems found, rules and open issues in `docs/ingestion-findings.md`. Problems **#12–#14**, which surfaced when testing other ePubs (Standard Ebooks corpus), are closed in v0.2.1, with generalization tests in `tests/corpus/`.

1. Loader for the format you own (preferably ePub).
2. Cleaner + Structurer → `data/processed/book.json` (chapters, sections, tables, pages).
3. Inspection script: prints the chapter tree, counts words per section, lists the tables found.
4. **Check by hand** 5–10 sections and all key tables (zones, hours per period).

**Learning:** RAG quality is born here. Broken tables = wrong numeric answers.
**Deliverable:** a reliable `book.json` + Cleaner tests with real examples of artifacts.

---

## Phase 2 — Golden dataset (before retrieval!) ✅ (v0.3.0)

> Status at closing: format, validation and `homerag eval check` done (ADR 0003: references are section ids). First golden set written by hand: 40 questions (multi_hop 4, conceptual 6, follow_up 3, factual 8, table 5, out_of_scope 4, non_english 10).

1. Write **30 initial questions** by hand covering every category (`factual`, `table`, `conceptual`, `multi_hop`, `out_of_scope`, `follow_up`).
2. For each one: a reference answer + the book section/span that supports it.
2b. All questions in English, plus ~10 `non_english` messages (including short questions and edge cases) to test the language gate.
3. Later: extend to 80–100, also with **reviewed** synthetic questions.

**Learning:** writing the questions forces you to understand what a "correct answer" means.
**Deliverable:** `eval/datasets/golden.jsonl` + a pydantic schema that validates it.

---

## Phase 3 — "Naive RAG" baseline + evaluation harness

The largest phase: it builds the whole pipeline end to end, plus the way to measure it. It is split in two, so that the first number arrives before any LLM cost and each half reaches `main` through its own pull request. Order of work: retrieval first, then its metrics on the golden set (deterministic and free), then the gate, the generator and the judge.

### Phase 3a — Retrieval baseline ✅ (v0.4.0)

> First baseline run (26 questions citing sections, top-5 dense retrieval, fixed 500/50 chunks): hit@5 0.77, recall@5 0.73, MRR 0.61. Weakest categories: `table` (hit@5 0.40) and `follow_up` (0.33, retrieved without rewriting); `multi_hop` always hits but finds 75% of the cited sections. 60% of the chunks cover two or more sections (ADR 0005). With 3–8 questions per category, one question moves a category by 0.12–0.33: differences are read per question, not only as means.

1. Dependencies, experiment config (YAML → pydantic), pipeline data types, device choice. ✅
2. Fixed-size chunker (500 tokens, overlap 50) over the running text of the book (ADR 0005). ✅
3. `bge-m3` embedder with an on-disk cache, in-memory `numpy` index per document and index key; `homerag index`. ✅
4. Dense top-5 retrieval; `homerag search` shows what retrieval returns for one question. ✅
5. **Retrieval metrics** (hit rate, recall@k, MRR) per question category on the golden set; `homerag eval run` saves a retrieval-only run. ✅

**Learning:** have a starting number, at zero API cost. It will probably be mediocre: that's fine.
**Deliverable:** first run in `eval/runs/` with retrieval metrics per category.

### Phase 3b — Generation and judge ✅ (v0.5.0)

> First full baseline run (30 answered questions, $1.14, about 3.6 s per answer): correct 0.77, faithful 0.97, paraphrase 1.00. Weakest: `table` (correct 0.30, declined 0.60) and `follow_up` (0.50). Most wrong answers are honest refusals when retrieval missed the cited section, so retrieval (Phase 5) comes before prompt work.

6. Language gate with `lingua-py`: non-English message → notice, no query. Gate accuracy (deterministic) scored by `eval run` on every golden question. ✅
7. Claude generator: `llm.py` (retries, cache, cost), prompt `answer_v1` with citations, answers in English, `qa.answer`; `homerag ask "question"` (ADR 0007). ✅
8. **LLM judge** (correctness, faithfulness, refusal on `out_of_scope`) + code-based answer checks + the full `eval run` (retrieval + generation, cost and latency per question) + `eval compare` (ADR 0008). ✅
9. Development tooling, once `eval run` exists: the `/experiment` skill and the `eval-analyst` subagent, with `docs/reading-a-run.md` as the guide they follow (see `docs/working-with-claude-code.md`). ✅

**Learning:** what a complete RAG answer costs, and how far a simple prompt gets.
**Deliverable:** first full run in `eval/runs/` with judged answers per category.

---

## Phase 4 — Shared demo: web chat over documents

Right after the first complete pipeline, before the optimizations: a web page reachable through a link, with no installation and no sign-in, where a visitor picks a document and chats with it. The build-in-public posts can then show the product working and people can try it; Phases 5–6 improve a product that is already online. Product rules: `docs/steering/product.md`, "Shared demo".

It is split in two. Most of the risk of a public demo comes from files sent by strangers: malicious files, other people's copyright and personal data, session isolation, indexing while the visitor waits. 4a avoids all of it by serving only documents chosen and prepared by the author, so the link can be public early, with the cost of questions as the main remaining risk. 4b adds uploads, planned in detail along the way.

### Phase 4a — Public demo on curated documents

1. **Curated documents**: 2–3 sports or technical documents in English whose license allows showing excerpts to the public (public domain or an open license such as Creative Commons); never the reference book. Each one is ingested and checked by hand like the reference book, with a small golden set, so the quality of the demo is measured.
   > Status: first document chosen, *Introduction to Exercise Science for Fitness Professionals* (CC BY 4.0, ADR 0010). Ingestion fixed for Pressbooks (v0.5.1), golden sets of 27 generated + 10 hand-written questions (`eval/datasets/exercise-science.md`). First full run: correct 0.91 / 0.85, faithful 1.00, hit@5 0.96, about $1.30. Phase 4a ships with this one document; more curated documents move to Phase 4b.
2. **Indexes built offline**: on the author's machine (GPU), published with the demo as read-only files shared by all visitors. The server only embeds the question, so it needs no GPU.
3. **Web chat** (Streamlit or Gradio, chosen at the start of the phase): pick a document, ask, read the answer with expandable citations (chapter/section + short excerpt). It calls the same `qa.answer()`: no logic in the UI. First on this machine, on the reference book.
   > Status: `homerag chat` with Gradio (ADR 0011), on this machine, on the curated document. Each citation opens in the chat (the whole chunk the model read) and in a source panel (the whole section with that chunk highlighted, the license, and a link to the book online).
4. **Cost and abuse limits**: a spending limit on the API key in the Anthropic console (the final safety net, independent of the code); a global daily budget in the app (the real ceiling: without accounts, per-visitor limits can be bypassed); per-visitor limits on questions; a clear message when one is reached. Questions are not stored beyond what answering needs, and the page says so.
   > Status: `demo/limits.py` (ADR 0013, moved by ADR 0015). Daily and total budgets in USD, an optional last day, and per-visitor questions per day, plus a maximum question length (the per-minute limit was removed). The values are environment variables, not committed. The spend is kept in `data/usage/ledger.json`; visitors are kept in memory only, under a daily-salted hash of the IP. Gradio's API is private and meets the same limits. The spending limit on the demo's key is set in the console. The two fixes before hosting (step 6) are done.
5. **Usage metrics**: aggregate counters only, never the text of the questions: visitors per day (counted with a hash of the IP and a salt that changes every day, kept briefly; no IP stored), questions per day per document (suggested question, free question, own API key), cost per question and budget used (the key number of 4a), latency per stage (language gate, embedding, retrieval, generation), messages refused by the language gate and "not enough information" answers (a sign of the wrong document or weak retrieval), score of the top retrieved chunk (low = probably off-topic), limits reached, errors and cold starts. Optional 👍/👎 with a comment; with an explicit opt-in ("save this question and answer to improve the demo, do not enter personal data") the exchange becomes material for the curated documents' golden sets, without it only the count is kept.
   > Moved to Phase 4b.
6. **Hosting** on a public URL (platform chosen at the start of the phase): secrets only in the platform's secret store; the deployed files are checked so that the reference book and its derivatives are never included. Two fixes come before the public link (ADR 0013):
   - **visitors' questions stay out of the on-disk caches** (`data/cache/llm/` keys each answer by the whole request, question text included; `data/cache/embeddings/` keeps a hash and a vector of every text embedded), so the page's "used only to answer them" stays true.
     > Done: the chat reads both caches for every question but writes them only for the document's suggested questions (the author's text). A suggested question asked once is then free for everyone. On a fresh host it is paid the first time it is asked; copying cache files to the host would need the same check as the other deployed files, since the local cache also holds the reference book's answers;
   - **the usage ledger lives on a persistent disk** (`data/usage/ledger.json`). On a host whose disk is wiped at each restart, the total budget would start again from zero. If the platform offers no persistent storage, the console spending limit on the demo's key is the only total cap.
     > Done on the code side: the path comes from `--ledger` or `HOMERAG_LEDGER`, and the chat prints the total spent so far when it starts, so a reset shows in the host's logs. Choosing the persistent disk belongs to the platform choice.

   > Status: platform chosen, Hugging Face Spaces (ADR 0014); the free tier is now ZeroGPU, and the app runs on its CPU without asking for the GPU. There is no persistent disk at first, and the console's spending limit is the total cap. The Space's files are ready (`space/`: README with bge-m3 preloaded, `app.py`, `requirements.txt`) with a step-by-step guide in `docs/hosting.md`. The private Space `Demo-Rag` builds on ZeroGPU (torch from the image, pydantic capped for gradio's `mcp` extra). First checks on the private Space (2026-11-30): models ready in 9.6–10 s on its CPU; three questions at $0.012–0.014 each, 3.4–4.4 s from the API; one X-Forwarded-For entry, so `HOMERAG_TRUSTED_PROXIES=1`. The Space is public and runs `main` (b784e50, with the chat layout fixes for short and narrow windows). Checks on the public Space (2026-11-30): five questions in a row from a logged-out browser, no ZeroGPU quota message; one X-Forwarded-For entry; $0.011–0.014 per question, 2.3–4.2 s from the API; models ready in 10.2–10.4 s at each start. The wake-up time after the Space's sleep (48 h without visits) was not measured: the models' part of a cold start is the `ready in N s` line above. The chat's layout was fixed for narrow and short windows and for phones (the columns never wrap their content to the right).
   > Done: `homerag deploy-files` copies only the Space's files into an empty folder: the code, the configs, and each curated document's `book.json` and index, with an `ATTRIBUTION.md`. It refuses anything from the reference book, the caches, ePubs and PDFs, secrets, and any other file under `data/`, before copying anything.
   > Done: the visitor's address comes from X-Forwarded-For when `HOMERAG_TRUSTED_PROXIES` says how many proxies stand in front of the chat; the log shows how many entries the header has, to check the value on the Space.
   > Done: the page opens at once and the models load in the background; only the first question waits for them, with a notice, and the log says how long the load took (the models' part of a cold start).

Also in the web chat before the public link: **streaming answers**, so the first words appear while the rest is generated (moved up from Phase 8: a visitor waits several seconds for a whole answer).
> Moved to Phase 4b.

In local use (the author, on the reference book) a 👍/👎 button saves the interaction as material for new golden set questions.
> Moved to Phase 4b.

Decisions recorded as ADRs at the start of the phase: UI framework, hosting platform, curated documents and their licenses, limit values. Screenshots and videos for posts show short paraphrased answers, never long excerpts of the book.

**Learning:** what it takes to put a RAG in front of other people: hosting, cost control, cost per question measured with real use.
**Deliverable:** a public link where anyone can chat with the curated documents, within a daily budget.

### Phase 4b — Document upload (planned along the way)

Visitors upload their own documents, as in NotebookLM. It brings back the risks that 4a avoids, so it is planned in detail with the numbers from 4a (cost per question, traffic) and may come after the optimizations. Starting point:
- **Upload and indexing**: ingestion and indexing while the page shows progress; indexing time measured first (the host's CPU, a GPU, or an embedding API; changing the embedding model is an experiment on the golden set).
- **Checks on uploaded documents, with clear messages** that say what happened and what to do next: DRM-protected, corrupt or unsupported file → rejected (DRM detection does not exist yet in the loader); not in English → rejected (same detection as the language gate, on a sample of the text); too large, or too large once decompressed (an ePub is a zip) → rejected, with a time limit on processing; extraction problems found by the generic quality report → a warning in plain words. Every check is tested with synthetic files, messages included.
- **Security on untrusted files**: zip bombs, XML external entities in the ePub parser.
- **Isolation and deletion**: a document and its index belong to the visitor's session only and are deleted after a time limit or on request; tested so that one session never reads another's files, also under concurrent use.
- **Terms of use and privacy notice** before the first upload: upload only documents you have the right to use; uploads serve only to answer their owner and are deleted afterwards; how long data is kept.
- Per-visitor limits on uploads; hosting resized for indexing.
- **Carried over from Phase 4a**, which closed with the public demo and its layout: streaming answers, usage metrics (step 5), the local 👍/👎 button, and more curated documents (2–3 in all).

**Deliverable:** visitors can upload an English ePub and chat with it, with a clear message for every rejected or badly extracted document.

---

## Phase 5 — Optimize retrieval (one experiment at a time)

Each row is an experiment with its own config; it is always compared with the previous best run. Rows are in the order they run (the numbers are only ids). Each experiment, kept or not, gets a section in `docs/experiments.md`.

| # | Experiment | Hypothesis |
|---|---|---|
| 5.1 | Structure-aware chunking (sections, intact tables) | Improves `table` and `factual` |
| 5.2 | Varying chunk size and k | Find the sweet spot |
| 5.3 | Hybrid dense + BM25 with RRF | Improves exact terms ("Build 2", "LTHR") |
| 5.5 | Cross-encoder reranker | Improves precision of the top 5 |
| 5.4 | Query rewriting with an LLM (multi-query or HyDE) | Improves vague questions or questions phrased differently from the book |
| 5.7 | Parent-child | Improves `multi_hop` / `conceptual` |
| 5.6 | Contextual chunking | Improves ambiguous chunks |
| 5.9 | Semantic chunking (cut where consecutive sentences stop being similar) | Helps documents with little structure; probably no gain on the reference book, so it is also measured on the corpus |

How to run them:
- **Before starting**, review this list as a cost/complexity versus expected-gain trade-off, using the baseline run: implementation effort, cost per run (LLM calls for contextual chunking and query rewriting), latency, and which question categories the baseline fails. The order of the experiments follows from that review, not from the numbering.
- **One lever at a time**, always against the previous best run; a lever is kept only if it improves the metric and the question category it was meant for.
- The chunking levers lie on three axes (`architecture.md` §5): where to cut, what to add to a chunk, what to give the LLM. Combinations across axes are tried last, starting from the levers that won.

### Review before starting (2026-12-23)

**What the baseline misses.** Book: retrieval-only run `20261126-152611-baseline` and full run `20261125-121518-baseline`. Exercise science: `20261126-153014` (27 generated questions) and `20261126-151348` (7 hand-written questions citing sections). A free probe with `top_k: 20` shows how far down the missed sections sit.

| | Book (26 questions) | Exercise science (27 + 7) |
|---|---|---|
| hit@5 / MRR | 0.77 / 0.61 | 0.93 / 0.75; 1.00 / 0.76 |
| Missed in the top 5 | 6: `table` 3, `follow_up` 2, `factual` 1 | 2 (`conceptual`, `factual`); none |
| Of those, inside the top 20 | 2 (ranks 11 and 12) | 1 (rank 8) |
| Hit, but first relevant chunk at rank 2–4 | 8 | 9; 3 |
| Chunks covering ≥ 2 sections | 60% (242 of 403) | 81% (227 of 279) |

- **Two of the three missed `table` questions cannot be fixed by retrieval**: the table they need is published as an image, and the text holds only its caption (`ingestion-findings.md` #3 and #7). The `table` hit@5 on the book stops at 3 of 5 whatever retrieval does, unless the five table images are transcribed ("Figures with Claude's multimodality", under "Later"). A third `table` question is retrieved at rank 1 but declined, probably because its table is cut across chunks (to check with `homerag search --text`).
- **`follow_up` misses need the question rewritten first** (Phase 6.3). Two questions (one `factual`, one `table`) are answered correctly without their cited section: their references may be too narrow.
- **The largest measured weakness is ranking, not hits**: on both documents most questions find their section, but often at rank 2–4, and most chunks cover several sections, which dilutes their vectors.

**The levers, weighed.** Effort is the code to write. Cost is per evaluation run, on top of the about $1.1 (book) and $1.3 (exercise science) that a full run costs when every answer is paid again, as it is after any change to the chunks. Latency is what the hosted demo (Hugging Face CPU) adds to each question.

| # | Lever | Effort | Cost per run | Demo latency | New dependency | Aimed at |
|---|---|---|---|---|---|---|
| 5.1 | Structure-aware chunking | Medium: a chunker in `CHUNKERS`, long sections split, tables intact | Retrieval free; answers paid again | None (index built offline) | No | Multi-section chunks, the split table, rank 2–4 questions |
| 5.2 | Chunk size and k | Config only | Free loop; larger k = longer prompts | Larger k = longer prompts | No | The sweet spot of the winning cutter |
| 5.3 | Hybrid dense + BM25 (RRF) | Medium: a second index, so `Retriever`'s signature changes | Free | Milliseconds | `rank-bm25`, or BM25 written in `numpy` (about 30 lines) | Exact terms; few missed questions hinge on them, since the golden questions use the reader's words |
| 5.5 | Cross-encoder reranker | Low: `sentence-transformers` already has it, the model is already chosen | Free | **Seconds**: a 568M-parameter model over 20 candidates on CPU, plus memory and a longer cold start (to measure on the Space) | No | MRR: the questions at rank 2–4 (8 on the book, 12 on exercise science) and the three found at ranks 8–12. Cannot reach sections outside the candidates |
| 5.4 | Query rewriting (multi-query, HyDE) | Medium: one LLM call before retrieval, a new prompt | Cents (a small model, cached) | One more API call (about 1 s), a fraction of a cent | No | Questions phrased far from the text; overlaps with Phase 6.3 |
| 5.7 | Parent-child | Medium: a parent lookup after retrieval | Longer prompts, every answer paid again | Longer prompts, more input cost per question | No | `multi_hop` recall (0.75) and partial answers; measured only by a full run |
| 5.6 | Contextual chunking | Medium: an enricher step after the chunker, prompt caching in `llm.py` | One LLM call per chunk (403 + 279) when the index is built: about $1 with a small model and the document cached, much less with only its chapter; each 4b upload would pay it too | None | No | Chunks that are ambiguous alone. A free variant comes first: prefix each chunk with its section path |
| 5.9 | Semantic chunking | Medium: sentence splitting + similarity | Free (local embeddings) | None | No | Documents with little structure: no expected gain on these two; matters for 4b uploads |

**Proposed order**: 5.1 → 5.2 → 5.3 → 5.5 → 5.4 → 5.7 → 5.6 → 5.9. The generic pipeline baseline (formerly 5.8) is not a lever but a build-versus-buy comparison, needs a new dependency and does not change the product: it moved to Phase 7 (7.3).
- 5.1 first: it targets the measured cause (diluted multi-section chunks, tables cut across chunks), costs nothing at query time and needs no dependency. Under ADR 0005's lenient rule ("at least one cited section"), one section per chunk can lower hit@k by construction: read it per question and confirm with the full run.
- 5.2 right after, because the sweet spot depends on the cutter, and the loop is free.
- 5.3 before 5.5: it is cheap and widens the candidate pool the reranker reorders.
- 5.5 has the largest expected gain on MRR, and the largest cost for the demo. It is kept only if its latency on the Space is acceptable.
- 5.4, 5.7 and 5.6 add LLM calls or longer prompts, so they come once the cheap levers are settled. 5.4 comes first of the three (the author's choice); it can later share its call with the follow-up condensing of Phase 6.3.
- Outside retrieval: transcribing the five table images is the only fix for two of the five `table` questions.
- Experiments are evaluated and decided on the golden set of the reference book (the author's choice, 2026-12-23, after the cost of running both). The exercise-science set measures the demo, so run it before a winning config changes the demo's.

> 5.1 done (2026-12-23): not kept, correct 0.77 → 0.70 (`experiments.md`).

**Learning:** understand *which lever moves which metric* and in which question category.
**Deliverable:** comparison report between runs + a reasoned choice of the best config, including its cost and complexity (recorded in an ADR).

---

## Phase 6 — Optimize generation

1. Prompt: strict grounding, citation format, answers in English keeping the book's terms.
2. Handling `out_of_scope`: explicit refusal.
3. Multi-turn: condensing the follow-up into a standalone question before retrieval.
4. **Judge calibration**: label ~30 answers by hand, measure judge/human agreement, fix the rubric.
4b. **Numeric match check** (code-based, free): the numbers in the reference answer must appear in the answer; aimed at `table` and `factual`, and a cross-check on the judge (architecture §7.3).
5. **Experiment: our citations vs the Claude API's native citations.** Pass the retrieved chunks as document/content blocks with citations enabled, so the API returns the cited text and its location; we keep our own metadata (chapter, section, printed page) to show the reader. Same golden set and judge: compare citation accuracy, faithfulness and prompt complexity against our prompt-based citation format. Answers whether citation handling is worth building ourselves.

**Deliverable:** faithfulness and refusal correctness measured and reliable.

---

## Phase 7 — Comparison with external baselines

The three baselines answer the same build-versus-buy question: how much does our own pipeline add over an approach that needs little or no pipeline at all?

1. **Long context**: a generator that receives the whole book in context with prompt caching.
2. **Managed "all-in-one" RAG**: the book uploaded to a hosted retrieval service (candidates to evaluate before the experiment: an LLM provider's file search, Bedrock Knowledge Bases, Vertex AI RAG Engine, Azure AI Search), with default settings. It stays **only** a point of comparison (ADR 0001). Copyright check first: uploading the book to a third-party service must be allowed for personal use and the data must not be shared or retained beyond the experiment.
3. **Generic pipeline baseline** (formerly experiment 5.8, moved here on 2026-12-23): ingestion and chunking with a public tool versus our ingestion, with the same retrieval, LLM and golden set. **Tool to be evaluated** before the experiment (candidates: LlamaIndex, Unstructured, Docling, pandoc + a simple chunker), based on ePub support, output quality and dependencies. Measures how much the data work is worth (tables, glossary, repeated pull quotes, roles) and on which question categories. Like the others, it stays **only** a point of comparison (ADR 0001: no framework in the main pipeline).

Same golden set and judge for all three: compare quality per question category, citation precision, cost and latency with the best RAG config.

**Learning:** understand concretely the trade-offs of RAG vs long context, and of a custom pipeline vs a managed one.
**Deliverable:** comparison table + conclusions in `docs/adr/`.

---

## Phase 8 — UI improvements (optional)

Only if the build-in-public phase asks for it; the RAG pipeline and its evaluation come first.

- Multi-turn conversation in the UI, using the follow-up condensing from Phase 6.
- Citations you can open: the cited section, with the cited passage highlighted.
- A page to review the 👍/👎 feedback and turn it into golden set questions.
- Cost and latency per answer, visible during development.

**Deliverable:** a chat that is pleasant to use and to show; every change keeps the logic in `qa`, not in the UI.

---

## Later (out of scope for now)

- **User-added sources, generalized** (the uploads of Phase 4b serve them): the Loader and Cleaner rules are already generic (they work on HTML semantics and on `Block`), but thresholds and expected values are tuned on a single book. To generalize:
  1. **ingestion corpus**: a few copyright-free ePubs/PDFs from different publishers (e.g. Project Gutenberg, Standard Ebooks, open-access articles), each with its own expected values, run as regression tests;
  2. **automatic quality report** computed on every uploaded file, with no expected values: generic invariants (coverage of the source text, heading structure, untitled tables, figures without captions, duplicate rate, anomalous blocks) → warnings to the user when a document is extracted badly (first shown to visitors in Phase 4b, then refined);
  3. **downstream evaluation**: a small golden set of questions for each corpus document (the curated documents of Phase 4a are the first ones), because ingestion quality is ultimately measured by the answers. The corpus favours sports and technical documents (manuals, guides, papers): the kind of document the product is evaluated on.

- **Figures with Claude's multimodality**: during ingestion, images (first tables published as images, then charts and illustrations) are passed to Claude, which transcribes tables to Markdown and describes figures. The generated text replaces the caption-only `figure` block and is cached, so each image is paid for once. Measured as an experiment: golden set questions that depend on figures, before and after.

- Multilingual: the language gate is replaced by an LLM query processor (answer language + query translated into English for retrieval) and the golden set is extended with the same questions in more languages.
