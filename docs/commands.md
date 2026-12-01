# Command cheat sheet

Commands available now, grouped by task. The full list is in `docs/steering/tech.md`. `uv run homerag --help` (or `<command> --help`) prints the live options.

Everything under `data/` is gitignored: outputs written there never reach the repository.

## Setup

| Command | What it does |
|---|---|
| `uv sync` | Install dependencies (never a direct `pip install`) |
| `uv run pre-commit install` | Enable the git hooks (once per clone) |

## Ingestion

| Command | What it does |
|---|---|
| `uv run homerag ingest data/raw/<book>.epub` | Load + clean + structure → `data/processed/book.json`. `--output <path>` to write elsewhere |
| `uv run homerag inspect data/raw/<book>.epub` | Quality report (numbers only, no book text). Exit code 1 on warnings |
| `uv run homerag dump data/raw/<book>.epub` | Raw loader blocks → `data/processed/blocks_raw.txt` |
| `uv run homerag dump data/raw/<book>.epub --clean` | Blocks after the Cleaner → `data/processed/blocks_clean.txt` |
| `git diff --no-index data/processed/blocks_raw.txt data/processed/blocks_clean.txt` | What the Cleaner changed |

## Index and search (Phase 3a)

| Command | What it does |
|---|---|
| `uv run homerag index` | Chunk + embed the document of `configs/experiments/baseline.yaml` → `data/index/<document>/<strategy>-<hash>/` (`vectors.npy`, `chunks.json`, `meta.json`). Reuses the index when it is up to date; rebuilds it when `book.json` or the chunking/embedding settings changed. First run downloads bge-m3 (~2.2 GB) into the Hugging Face cache |
| `uv run homerag index --config configs/experiments/<name>.yaml` | Same, for another experiment. Experiments that change only retrieval, generation or judge settings share the same index |
| `uv run homerag search "How long is the base period?"` | Retrieval only, no LLM: rank, score, chunk id, section path, page of the top-k chunks. Needs the index (`homerag index`) |
| `uv run homerag search "..." --text` | Same, plus a short snippet of each chunk, for your own terminal only (never paste it into issues, posts or logs) |

Embeddings are cached in `data/cache/embeddings/` (one `.npy` per model + text): deleting the folder only costs recomputation.

## Ask (Phase 3b)

| Command | What it does |
|---|---|
| `uv run homerag ask "How long is the base period?"` | Full answer: language gate, retrieval, Claude with the `answer_v1` prompt. Prints the answer with `[n]` markers, the cited sections and pages, tokens and cost (about a cent). Needs the index and `ANTHROPIC_API_KEY` in `.env` (see `.env.example`) |
| `uv run homerag ask "..." --config configs/experiments/<name>.yaml` | Same, with another experiment's model, effort, prompt or retrieval |
| `uv run pytest -m integration` | Also runs two real Claude calls, an answer and a judge verdict (a few cents); skipped without an API key |

Answers are cached in `data/cache/llm/` (one JSON per request): asking the same question with the same config again costs nothing and prints "cached, not paid again".

## Web chat (Phase 4a)

| Command | What it does |
|---|---|
| `uv run homerag chat` | Web chat on http://127.0.0.1:7860, this machine only. Pick a document from `configs/documents.yaml` (for now the openly licensed one), ask in English, and check each answer: every cited chunk opens under the answer, and the source panel shows the whole cited section with the passage the model read highlighted. Needs each document's index and `ANTHROPIC_API_KEY`; about a cent per question. Only the document's suggested questions are cached like `ask`: any other question is answered from the cache if it is already there, but never written to it. Ctrl+C to stop |
| `uv run homerag chat --port 7861` | Same, on another port |
| `uv run homerag chat --host 0.0.0.0` | Same, reachable from other machines: only on a host, behind its proxy (the Space's `app.py` does this). On your own machine keep the default, 127.0.0.1 |
| `uv run homerag chat --documents <file>.yaml` | Same, with another list of documents (title, author, license, URL, experiment config) |
| `uv run homerag chat --ledger <file>.json` | Same, keeping the demo's spend in another file (default `data/usage/ledger.json`; or the `HOMERAG_LEDGER` environment variable, read from the environment only, not from `.env`). On a host it must be on a persistent disk. At start the chat prints the total spent so far: back at zero after a restart means the file was lost |
| `uv run homerag chat --privacy-url <url>` | Same, with a link to the privacy notice at the bottom of the page, next to the line asking visitors not to enter personal or health data. The Space's `app.py` passes its README's "Privacy" section; on your own machine there is no link |

The page opens at once; bge-m3 loads in the background (about 20 s with a GPU), and only a question asked before it is ready waits for it. Each question is answered on its own: follow-ups are not rewritten yet.

The chat does not start without its cost and abuse limits (ADR 0013), set in `.env`: `HOMERAG_DAILY_BUDGET_USD`, `HOMERAG_TOTAL_BUDGET_USD`, `HOMERAG_ENDS_ON` (optional date), `HOMERAG_VISITOR_QUESTIONS_PER_DAY`, `HOMERAG_MAX_QUESTION_CHARS`, and `HOMERAG_TRUSTED_PROXIES` (optional, default 0: how many proxies in front of the chat append to X-Forwarded-For; 1 or more only on a host). The spend so far, per day and in total, is in the spend ledger `data/usage/ledger.json` (no question, no IP address). Deleting it starts both budgets from zero. What each variable limits: the README, "Quick start".

## Hosted demo (Phase 4a, ADR 0014)

| Command | What it does |
|---|---|
| `uv run homerag deploy-files` | Check the files the Hugging Face Space receives and copy them into `build/space/` (gitignored), which must be empty or missing: `src/homerag/`, `pyproject.toml`, `uv.lock`, `configs/documents.yaml` and each listed document's experiment config, `book.json` and index, plus an `ATTRIBUTION.md` (ADR 0010). Anything from the reference book, `data/cache/`, an ePub or PDF, a `.env` file or any other file under `data/` stops it before a file is copied (exit code 1, every problem listed). Run it from the project folder, after `homerag index` on each document. Free, offline |
| `uv run homerag deploy-files <folder>` | Same, into another empty folder |
| `uv run homerag deploy-files --documents <file>.yaml` | Same, for another list of documents (inside the project folder) |

The folder is what you upload to the Space: nothing else of the project goes there. The Space's own files (`README.md` with its settings, `app.py`, `requirements.txt`) come from `space/` and land at its root. Step-by-step deploy: `docs/hosting.md`.

After changing dependencies (`uv.lock`), regenerate the Space's requirements; a unit test fails until you do:

| Command | What it does |
|---|---|
| `uv export --no-dev --no-hashes --no-emit-project --no-emit-package torch --emit-index-url --output-file space/requirements.txt` | The Space's runtime dependencies pinned as in `uv.lock`, without torch (ZeroGPU's image brings it) |

## Golden set

| Command | What it does |
|---|---|
| `uv run homerag sections` | List section ids, page ranges and `[EXCLUDED]` flags (no book text) → `data/processed/sections.txt`: the ids to cite. `--book` / `--output` for other paths. Re-run after every `ingest`; cite only sections without `[EXCLUDED]` |
| `uv run homerag eval check` | Validate `eval/datasets/golden.jsonl` and check that every cited section exists in `data/processed/book.json` and is indexed. Exit code 1 on any problem |
| `uv run homerag eval check <file.jsonl> --book <book.json>` | Same, on another file or book |
| `uv run homerag eval check eval/datasets/exercise-science.jsonl --book data/processed/exercise-science/book.json` | Check a curated document's golden set (and `exercise-science-human.jsonl`); ingest the book first, see `eval/datasets/exercise-science.md` |
| `uv run homerag eval check eval/datasets/example.jsonl` | Try the format on the synthetic example (its section ids are made up, so they are reported) |
| `uv run homerag eval run` | Run `configs/experiments/baseline.yaml` on the golden set and print three tables: **retrieval** (hit@k, recall@k, MRR per category), **generation** (judge: `correct`, `faithful`, `declined`; code checks: `cites`, `cites_ok`, `english`, `copied`, `paraphrase`; `cost_usd` and `latency_s` per question) and the **language gate**, plus the run's cost. Saves `eval/runs/<date-time>-<name>/` (`config.yaml`, `results.jsonl` with one row per question, `metrics.json`, `meta.json`). About $1 the first time; a repeated run with the same config is served from the cache. Needs `ANTHROPIC_API_KEY` |
| `uv run homerag eval run --retrieval-only` | Gate and retrieval only: free, fast, no API key. The loop for retrieval experiments |
| `uv run homerag eval run --config configs/experiments/<name>.yaml` | Same, for another experiment; `--golden <file>` for another golden set |
| `/experiment <name> [what to change]` (in Claude Code) | The whole experiment procedure: config, run, comparison through the `eval-analyst` subagent, `exp:` commit (`docs/working-with-claude-code.md`) |
| `uv run homerag eval compare <run_a> <run_b>` | Run B against run A (folders, or their names in `eval/runs/`): metric changes per category, gate, cost, and the questions that got worse or better (`mrr`, `correct`, `faithful`, `cites`, `paraphrase`). Free. Runs saved before v0.5.0 must be run again |

How to interpret the numbers: `docs/reading-a-run.md`.

Typical loop while writing questions:
1. `uv run homerag ingest data/raw/<book>.epub` (only if `book.json` is missing or ingestion changed);
2. `uv run homerag sections`, then find the section in `data/processed/sections.txt` and copy its id;
3. write the line in `golden.jsonl` (format: `docs/architecture.md` §7.1);
4. `uv run homerag eval check`;
5. `golden.jsonl` is gitignored (ADR 0004): keep a backup of your own. Every commit that touches code still re-runs the check against the current ingestion.

## Quality (definition of done)

| Command | What it does |
|---|---|
| `uv run ruff check . --fix` | Lint, with automatic fixes |
| `uv run ruff format .` | Format |
| `uv run mypy src` | Type check (`--strict`) |
| `uv run pytest` | All tests: unit + real book + corpus (book/corpus skipped when the files are missing) |
| `uv run pytest tests/unit` | Unit tests only: the fast loop (< 1 s) |
| `uv run pytest -m book` | Real-book checks only, including the golden-set references |
| `uv run pytest -m corpus` | Generalization on the ePubs in `data/corpus/` |
| `uv run pre-commit run --all-files` | Run every git hook without committing |

All green before calling something done:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```

## Branches and pull requests

Every change reaches `main` through a pull request (rules: `docs/steering/conventions.md`, "Git").

| Command | What it does |
|---|---|
| `git switch main && git pull` | Start from an up-to-date `main` |
| `git switch -c <type>/<name>` | New branch: `feat/phase-3-…`, `exp/<name>`, `fix/…`, `docs/…`, `chore/…` |
| `git push -u origin <type>/<name>` | Publish the branch; the output prints the link to open the pull request |
| `git switch main && git pull && git branch -d <type>/<name>` | After the merge on GitHub: update `main` and delete the local branch |
| `git tag -a vX.Y.Z -m "…" && git push origin vX.Y.Z` | Phase release: annotated tag on the merge commit in `main` |
