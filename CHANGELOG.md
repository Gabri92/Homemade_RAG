# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [SemVer](https://semver.org/) (0.x while in development).

## [Unreleased]

### Added
- Chunking strategy `sections` (experiment 5.1): a chunk never crosses a section, whole blocks are packed up to the chunk size, only a longer block is cut into overlapping windows, and a table is never split. The baseline configs still use `fixed`.
- `docs/experiments.md`: one section per pipeline experiment, kept or not, with the architecture before and after (diagrams), the reason for the change and the eval comparison. It opens with the baseline; `/experiment` now writes the section.
- Phase 5 review in `docs/roadmap.md`: what the baseline misses on both golden sets (with a free top-20 probe), each retrieval lever weighed by effort, cost per run, latency on the hosted demo and new dependencies, and a proposed order (5.1 → 5.2 → 5.3 → 5.5 → 5.4 → 5.7 → 5.6 → 5.9, with the generic pipeline baseline, formerly 5.8, moved to Phase 7 as 7.3). The roadmap also records the order of the remaining phases: 5 → 6 → 7 → 4b → 8.
- Privacy notice for the public demo, in the Space's README (section "Privacy"). It names the controller and a contact, says what is processed, why and for how long, where the data goes (Anthropic and Hugging Face, in the US) and the visitor's rights. At the bottom of the page, under both columns (also when they are stacked on a phone), the chat now asks visitors not to enter personal or health data, with a link to the notice. The link comes from `homerag chat --privacy-url`, which the Space's `app.py` builds from `SPACE_ID`; on this machine there is no link.

## [0.6.1] - 2026-11-30

### Fixed
- Web chat in a narrow and short PC window: the stacked columns no longer overlap (the document menu over the list of sources). A stacked column now has a minimum height instead of a fixed one, so a column taller than the window pushes the next one down.

## [0.6.0] - 2026-11-30

Phase 4a: the public demo. A web chat over an openly licensed exercise-science textbook, with cited sources, cost and abuse limits, hosted on Hugging Face Spaces.

### Added
- The Hugging Face Space's own files (ADR 0014), in `space/`, copied to the Space's root by `homerag deploy-files`. `README.md` holds the Space's settings (`sdk: gradio`, bge-m3 preloaded when the Space is built) and its public page (attribution, limits, privacy). `app.py` starts the chat on `0.0.0.0`. `requirements.txt` is exported from `uv.lock`, with torch's CPU build, and a test checks that it matches the lock. `homerag chat --host` (default 127.0.0.1) sets the address the chat listens on. Step-by-step deploy guide: `docs/hosting.md`.
- `homerag deploy-files` (ADR 0014, `demo/deploy.py`): the hosted demo's files, checked and copied into an empty folder (`build/space/` by default) to upload to the Space. Only the code, the configs and each curated document's `book.json` and index go, with an `ATTRIBUTION.md` (ADR 0010). An ePub or PDF, the on-disk caches, a `.env` file, the reference book's files, or any other file under `data/` stop the copy before it starts.
- The visitor's address behind a proxy (ADR 0013, 0014): `HOMERAG_TRUSTED_PROXIES` (optional, default 0) says how many proxies append to X-Forwarded-For, and `limits.visitor_address` trusts only their entries, so the per-visitor limits work on a host and a visitor cannot pick an address. The chat logs the number of entries in the header, never an address.
- Claude Code context check (`UserPromptSubmit` hook, `.claude/hooks/context_check.py`): it measures a session's context from its transcript and, past 150k and 300k tokens, asks Claude once to propose continuing in a new session with a hand-over brief.
- First curated document of the Phase 4a demo, *Introduction to Exercise Science for Fitness Professionals* (CC BY 4.0): experiment config `exercise-science-baseline.yaml` and two committed golden sets. `exercise-science.jsonl` has 27 questions written by Claude Haiku from seeded, sampled sections, checked for overlap with the passage and verified against it. `exercise-science-human.jsonl` has 10 hand-written questions, kept apart to measure the generator's bias. The method and prompt are in `eval/datasets/exercise-science.md`.
- ADR 0010: how a curated document is chosen (license checked in the document; NC and ND excluded), attribution wherever its material appears, and why the files stay out of git. Attribution for the first document next to its golden set and in the README. A corpus test checks the SHA-256 of the edition the golden set cites.

- Local web chat, `homerag chat` (Gradio, ADR 0011): pick a document from `configs/documents.yaml` (for now only the openly licensed one), ask, and check every answer at two depths. Each cited chunk opens under the answer. A source panel shows the whole cited section with the passage the model read highlighted, its pages, the license and a link to the book online. New `qa.passages()` and `models.Passage`, so the page only calls and lays out.
- Cost and abuse limits for the web chat (ADR 0013, new `limits.py`). The limits are a daily and a total budget in USD (the total never resets), an optional last day, and per-visitor questions per day and per minute, plus a maximum question length. A question over a limit gets a plain message, with no number in it, and costs nothing. The values come from `HOMERAG_*` variables, and `homerag chat` does not start without them. The spend is kept in `data/usage/ledger.json`. Visitors are kept in memory only, under a daily-salted hash of the IP. The page's events are private to Gradio's API and meet the same limits.
- Suggested questions in the web chat: up to four per document (`suggested_questions` in `configs/documents.yaml`), shown inside the empty chat for a reader who does not know the document; a click asks one. The document menu moves under the question box.

- ADR 0014: the public demo will be hosted on Hugging Face Spaces, free CPU tier. The ADR covers the CPU latency measured for bge-m3, the platforms compared, why there is no persistent disk at first (the console's spending limit is the total cap), and what is still to build.

### Fixed
- Web chat on phones and in narrow or short windows: Gradio's columns no longer wrap their last item to the right, out of the window (the source panel on a phone, the document menu on a PC); the list of sources scrolls past 40% of the window, so the source panel always keeps room.
- The web chat's layout between 721 and 767 px wide (a narrow window, or a zoomed page): Gradio already stacks the two columns there, so the chat now fills the window and the sources go under it, as on a phone, instead of both sharing one window's height and the chat disappearing.
- The web chat's question box no longer disappears in a short or narrow window: the chat's box keeps room for it under the chat, and the page scrolls instead.
- The Hugging Face Space builds on ZeroGPU, now the only free hardware for Gradio Spaces (ADR 0014, update). `space/requirements.txt` no longer names torch, since ZeroGPU's image brings torch 2.13.0 and refuses other builds; the lock pins torch 2.13.0 on Linux so CI tests the same version, and caps pydantic at 2.12.5 for gradio's `mcp` extra, which the Space installs. `space/app.py` declares a `@spaces.GPU` function that is never called, because ZeroGPU stops an app without one; the chat stays on the CPU.

### Changed
- The demo's code has its own package, `homerag/demo/` (ADR 0015): the top-level modules of `src/homerag/` are now only the RAG core. `limits.py` moves there unchanged (`homerag.demo.limits`), and an architecture test checks that the core never imports `demo/`.
- No per-minute limit on a visitor's questions any more (ADR 0013, update): a visitor can ask several in a row. The daily limit per visitor and the global budgets stay. `HOMERAG_VISITOR_QUESTIONS_PER_MINUTE` is no longer read.
- `interfaces/chat.py` grew past ~300 lines and becomes the `interfaces/chat/` package: `documents.py` (the documents and their background load), `answers.py` (one question laid out as chat messages and source panels, no gradio) and `page.py` (the Gradio page, the only module that imports gradio, now checked by `test_architecture.py`). Same behaviour; the chat's synthetic document moves to `tests/conftest.py`.
- The web chat opens at once: each document's index and book are opened at start, so a missing file still stops it, while the embedding model loads in the background (new `qa.load_models`). Only the first question waits for it, with a notice; the log says how long the load took, or why it failed.
- Interfaces apart from the RAG core (ADR 0012): `cli.py` and `chat.py` move to `src/homerag/interfaces/`, and the `homerag` command points at `homerag.interfaces.cli:app`. `tests/unit/test_architecture.py` checks the structure rules on the imports: the core never imports the interfaces, each external library stays in its module, `models.py` imports no project module.
- `embedding.py` split out of `index.py` (304 lines, two reasons to change): device, tokenizer, embedders and their cache in one module, the vector index in the other.
- Tests: one `FakeLLM` and the fake resources in `tests/conftest.py` instead of four copies. Shorter functions (`run_experiment`, `anthropic_llm`, `build_app`), and a comment for every `Any`.
- `eval/run.py` (314 lines) split by reason to change: `eval/parts.py` runs and scores each part (gate, retrieval, generation), `eval/report.py` also builds the rows of the run file next to `RUN_FORMAT`, and `eval/run.py` keeps `run_experiment`.
- Web chat layout follows the screen. Chat and source panel take their height from the window, so the question box stays in view. On a phone the header shrinks, the panel goes under the chat, and picking a source scrolls the page to it.

### Fixed
- Web chat (ADR 0013): a visitor's own question is no longer written to the on-disk embedding cache either. `data/cache/embeddings/` kept a hash and a vector of every free question. `embedding.cached(..., store=False)` reads that cache but never writes it, and `qa.load_models` now returns two views of the same models, one writing the caches (the suggested questions, the CLI) and one only reading them (`qa.with_caches`). Indexing, `homerag ask` and the eval runs are unchanged.
- Web chat, before hosting (ADR 0013): a visitor's own question is no longer written to the on-disk LLM cache (`llm.cached(..., store=False)` reads the cache but never writes it), so it is kept nowhere. The document's suggested questions stay cached. The ledger's path can also come from `HOMERAG_LEDGER`, for a persistent disk on a host, and `homerag chat` prints the total spent so far when it starts, so a ledger lost in a restart shows up.
- Web chat: when the Claude API cannot answer (down, out of credit, over the console spend limit), the visitor reads "The demo cannot answer right now. Please try again later." instead of a generic error, and the question costs nothing. `llm.py` turns API errors into `LLMUnavailableError`, which `homerag ask` also reports as an error line.
- Web chat: the time until daily limits reset reads "in 2 h" on the hour, not "in 2 h 0 min".
- Web chat: the question box keeps its height when the window is short (it could shrink and clip the send button), with room around the text and the button centered.
- Web chat: the chat and the question box share one box, and the document menu has its own box under it (they were merged into one form).
- Web chat fits the window with no page scroll, at any size: the page is a flex layout (`fill_height`) where only the chat and the source panel grow, and long text scrolls inside them instead of fixed pixel offsets. The document header moves to the top of the chat column, so on a phone the header, menu, chat and question box fit one screen, and on a wide screen the source panel starts at the top.
- Ingestion (findings #20, #21): an untitled table whose first row spans every column takes it as its title (new Cleaner step `title_from_spanning_row`, after the intro rule); multiple-choice quiz sections, recognised from their content, get the role `quiz` and are not searched. Only the Pressbooks book changes: untitled tables 8 → 2, 4 quiz sections excluded.

## [0.5.1] - 2026-11-26

Fixes on `main` after Phase 3b: ingestion of Pressbooks open textbooks, the first candidate document for the Phase 4a shared demo.

### Changed
- The ePub loader is now the package `ingest/epub/` (`loader`, `html`, `tables`, `roles`, `pressbooks`), with the same public functions and no change in behaviour (ADR 0009). A publishing tool's conventions are used only where the EPUB semantics are missing.
- README: what you need to run the project, and its limits.

### Fixed
- Ingestion of Pressbooks ePubs (open textbooks, findings #17–#19): roles from the first `<div>` when a file has no `epub:type`, so cover, title page, copyright and table of contents are no longer searchable; chapter titles no longer doubled (note numbers in headings, chapter number and authors dropped; new Cleaner step `remove_repeated_headings`); figure captions inside `<figure>` and text in `<div>`s without `<p>` are kept (coverage 96.0% → 99.6%). The reference book's ingestion is unchanged. The Pressbooks book joins the corpus regression tests.
- `/experiment` skill: the run cost is written in words, because `$1` in a skill is replaced by the first argument.

## [0.5.0] - 2026-11-24

Phase 3b: generation and judge. The first complete pipeline, measured end to end: correct 0.77, faithful 0.97, gate 40/40, about $1 per full run.

### Added
- `forbid-secrets` pre-commit hook: refuses `.env` and its variants, `CLAUDE.local.md`, `notes/` and `.claude/settings.local.json` even after `git add -f`; `.gitignore` now covers `.env.*` (except `.env.example`) and `.claude/settings.local.json`.
- `docs/reading-a-run.md`: how to read a run, column by column, and from symptoms to causes and levers. The `/experiment` skill (`.claude/skills/experiment/`) runs an experiment end to end; the `eval-analyst` subagent (`.claude/agents/`) reports on one or two runs following the guide.
- LLM judge (`eval/judge.py`, prompt `judge_v1`, ADR 0008): one structured-output call per answer to `claude-opus-5-5` returning reasoning, correctness (correct / partial / incorrect), faithfulness and whether the answer declines. Code-based answer checks in `eval/metrics.py`: cites a source, cites only real sources, English, longest run copied from a source (`evaluation.max_copied_words`).
- Full `homerag eval run`: gate, retrieval, answers and judge, with cost and latency per question; `--retrieval-only` for the free loop. Run files moved to `eval/report.py` (`RUN_FORMAT` 2: one `results.jsonl` row per question, `metrics.json` by part, no `gate.json`). `homerag eval compare <run_a> <run_b>`: changes per category and the questions that got worse or better. First full baseline: correct 0.77, faithful 0.97, $1.14.
- Structured outputs and per-call latency in `llm.py`; `judge.max_tokens` in the experiment config.
- Claude generator: `llm.py` (the only module importing `anthropic`: `LLMRequest` -> `Completion`, on-disk answer cache in `data/cache/llm/`, cost from a price table, server-side refusal fallbacks), prompt `answer_v1`, `qa.answer` (gate -> retrieval -> generation -> citations built from chunk metadata, ADR 0007) and `homerag ask "question"`. `Usage` and `Citation.source` in the data types; `generation.max_tokens` 4096 in the baseline.
- `.env.example`; `.claude/settings.json` denies Claude Code reading `.env`.
- Language gate (`language.is_english`, `build_detector`, `NOTICE`; ADR 0006): local, deterministic detection with `lingua-py` among the configured languages; a message is blocked only when a non-English language reaches `min_confidence`, and messages under `min_words` always pass. New `language_gate` section in the experiment config.
- Gate accuracy in `homerag eval run`: every golden question goes through the gate (`eval/metrics.gate_metrics`: accuracy, English blocked, non-English passed); saved in `gate.json` and printed with the misjudged ids. Baseline: 40/40 correct.

### Changed
- Roadmap: Phase 4 becomes the shared web demo, before the optimizations: 4a a public demo on curated, openly licensed documents (indexes built offline, cost limits); 4b document upload, planned along the way. Product, architecture and the risk notes follow.
- Uploaded documents must be in English, like questions (product.md, architecture §4.1).
- Reproducibility no longer relies on `temperature` (the API rejects it): fixed `effort` per config plus on-disk caches (`tech.md`).
- Run files: `RUN_FORMAT` 2 (one `results.jsonl` row per question, `metrics.json` by part, no `gate.json`). Runs saved by 0.4.0 must be run again to be compared.

## [0.4.0] - 2026-11-24

Phase 3a: retrieval baseline. First measured number at zero API cost.

### Fixed
- Section ids are always unique: the suffix for repeated title paths no longer collides with a title ending in a number (ingestion finding #16).

### Added
- Retrieval evaluation: `eval/metrics.py` (hit@k, recall@k, reciprocal rank, means per category), `homerag eval run` saving `config.yaml`, `results.jsonl`, `metrics.json`, `meta.json` to `eval/runs/`; `evaluation.ks` in the experiment config. First baseline: hit@5 0.77, recall@5 0.73, MRR 0.61 over 26 questions.
- Dense retrieval (`retrieval.dense_search`, registry `RETRIEVERS`): cosine similarity on normalized vectors, stable ranking on ties, refuses a question vector from another model; `homerag search "question" [--text]` prints the ranking.
- `homerag index`: chunk + embed a document into `data/index/<document>/<strategy>-<hash>/`; the folder key hashes only the chunking and embedding settings, so experiments that change retrieval or generation share one index. An index built from another `book.json` (fingerprint in `meta.json`) or in another format is refused and rebuilt.
- Embedders registry `EMBEDDERS` (`local`: sentence-transformers, fp16 on GPU) and an on-disk embedding cache (one `.npy` per model + text, atomic writes).
- Fixed-size chunker (`chunking.fixed_size_chunks`, registry `CHUNKERS`): token windows with overlap over the running text, counted with the bge-m3 tokenizer (`index.token_spans_for`).
- ADR 0005: a chunk may cover several sections; it is relevant when at least one of them is cited.
- `tests/integration/` with the `integration` marker applied per folder.
- Experiment configs: `configs/experiments/baseline.yaml`, validated by `load_experiment` (frozen, unknown fields and invalid values rejected with the file name).
- Data types `SectionRef`, `Chunk`, `RetrievedChunk`, `Citation`, `Answer`.
- `resolve_device`: `device: auto` uses CUDA only if a test computation succeeds, otherwise CPU with a warning.
- Phase 3 dependencies: `anthropic`, `numpy`, `sentence-transformers` + `torch` (CUDA build on Windows, CPU build on Linux CI), `lingua-language-detector`, `pyyaml`; `types-pyyaml` for mypy.
- `README.md`: project overview, unofficial-project notice, how the book and the golden set stay out of the repository.
- ADR 0004: the golden set is kept local.
- CI on GitHub Actions: every pull request and push to `main` runs all pre-commit hooks on all files.
- Pull request template with the definition-of-done, experiment, docs and copyright checklist.

### Changed
- Roadmap: Phase 3 split into 3a (retrieval baseline) and 3b (generation and judge); the minimal chat moves to Phase 4, right after the first complete pipeline; optimization and comparison phases become 5–8.
- Changes reach `main` through pull requests merged with a merge commit (`docs/steering/conventions.md`, "Git").
- `eval/datasets/golden.jsonl` is gitignored and refused by the `forbid-book-files` hook; `example.jsonl` stays the committed format example.
- The pull-quote test fixture is fully synthetic.
- Package and CLI renamed to `homerag` (`uv run homerag ...`), matching the repository; `book.json` schema 2 (field `homerag_version`): regenerate it with `homerag ingest`.

## [0.3.0] - 2026-11-19

Phase 2 — golden dataset: format, validation against the book and the first 40 hand-written questions.

### Added
- Golden dataset format: `GoldenQuestion` schema and `load_golden` (`eval/dataset.py`), with per-category rules; synthetic `eval/datasets/example.jsonl`.
- `check_references`: golden-set section ids must exist in the book and be indexed; enforced by `tests/book/test_golden.py` (ADR 0003).
- `homerag eval check`: validates the golden set against `book.json`.
- First golden set (`eval/datasets/golden.jsonl`): 40 hand-written questions covering every category, with paraphrased reference answers and section references.
- `homerag sections`: lists section ids, pages and excluded flags (no book text) in `data/processed/sections.txt`, to find the ids the golden set cites.
- The pre-commit `pytest` hook also runs on changes to `eval/datasets/*.jsonl`, so golden-set references are checked before every commit.
- Pre-commit hook `forbid-book-files`: refuses `data/`, `eval/runs/`, `*.epub` and `*.pdf` even after `git add -f`.
- Pre-commit hook `pytest`: the full test suite runs on every commit that touches Python files, `pyproject.toml` or `uv.lock`.
- Claude Code `Stop` hook (`.claude/hooks/check_done.py`): lint, types and unit tests before Claude ends a turn with code changes.
- Placeholder modules for Phase 3 (`chunking`, `index`, `retrieval`, `language`, `llm`, `qa`, `eval/`, `prompts/`), docstring only.
- `docs/working-with-claude-code.md`: Claude Code setup, planned skills and subagents.

### Changed
- All documentation translated to English (the project is built in public); answers are English only, as in the rest of the docs.

## [0.2.1] - 2026-11-18

### Added
- `inspect` check "words glued to numbers" (leftover note references).
- Generalization tests on public-domain ePubs from Standard Ebooks (`tests/corpus/`, marker `corpus`).

### Fixed
- A headingless section (e.g. a title page) became the parent of every following chapter (#12).
- File roles now also come from each file's own `epub:type`, most specific type first; imprint, colophon and lists of illustrations are excluded, notes and appendices included (#13).
- Note references and backlinks are stripped from the text instead of sticking to words (#14).

## [0.2.0] - 2026-11-18

Phase 1 — ingestion and inspection. Known open issues (#12–#14 in `docs/ingestion-findings.md`) affect other ePubs, not the reference book.

### Added
- `Block`: format-independent intermediate representation for ingestion.
- ePub loader (`load_epub`): reads documents in spine order and converts headings, paragraphs, list items and tables (as Markdown) into blocks.
- `homerag` CLI (typer) with the `dump` command: writes the raw loader output to `data/processed/blocks_dump.txt`.
- `figure` blocks: each image becomes a block carrying the caption of its container.
- Real-book regression tests (`tests/test_book_quality.py`, marker `book`), skipped when the book is absent.
- `docs/ingestion-findings.md`: findings from the book inspection, with rules and regression tests.
- Cleaner (`ingest/cleaning.py`): `merge_continued_tables` joins tables split across `<table>` elements; `attach_intro_to_untitled_tables` titles untitled tables with their intro paragraph.
- Cleaner rule `remove_pull_quotes`: drops pull quotes that repeat a sentence of a longer nearby block (157 removed on the book, 0 body paragraphs).
- `homerag dump --clean`: dumps the cleaned blocks to `blocks_clean.txt` (raw dump renamed `blocks_raw.txt`).

- `Block.role` (landmark type of the block's file, default `body`) and `Block.page` (printed-page label where the block starts, from EPUB page markers); both shown in the dump.

- Structurer (`ingest/structure.py`): sections from headings across files, stable path-based ids, roles with front-matter inference (#11), `include` policy, page ranges; `Book`/`Section` models.
- Generic quality report (`ingest/quality.py`) and the `homerag inspect` command: text coverage, headings, untitled tables, duplicates within a section, pages; exit code 1 on warnings.
- `book.json` with `schema_version` (`save_book`/`load_book`) and the `homerag ingest` command.

### Fixed
- Glossary definitions (`<dl>`/`<dt>`/`<dd>`) were dropped: each term is now a "term: definition" paragraph.
- Table titles in `<caption>` were dropped: they are now the first line of the table block.
- Merged cells (`rowspan`/`colspan`) shifted values into the wrong columns: the grid is now expanded.
- Figure captions were emitted as loose paragraphs.

## [0.1.0] - 2026-11-16

### Added
- Project bootstrap: architecture, roadmap, steering docs, ADR 0001.
- Tooling: uv, ruff, mypy --strict, pytest, pre-commit.
- `Settings` loading `ANTHROPIC_API_KEY` from `.env`.
