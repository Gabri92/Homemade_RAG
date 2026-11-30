# ADR 0015 — The demo's code in its own package, apart from the RAG core

- **Date:** 2026-11-30
- **Status:** accepted

## Context
Hosting the demo (ADR 0014) needs a list of the files the Space receives and a check that refuses the reference book. That code is the second module that exists only for the public demo, after `limits.py` (ADR 0013). Both sat, or would sit, at the top of `src/homerag/`, next to the modules of the RAG pipeline.

The author wants the top of the package to show the product's core at a glance: ingestion, chunking, embedding, index, retrieval, language gate, LLM access, question answering, data types and configuration. What serves something else already lives in a subpackage: `eval/` (the evaluation harness) and `interfaces/` (what talks to a person, ADR 0012).

## Decision
- **The top-level modules of `src/homerag/` are the product's core.** Anything else lives in a subpackage named after what it serves.
- **`src/homerag/demo/`** holds what the public demo needs beyond the RAG:
  - `limits.py`, moved unchanged from `homerag/limits.py` (cost and abuse limits, ADR 0013);
  - `deploy.py`, new: what the Space receives and the check on it (ADR 0014).

  Its settings stay in `config.py` (`LimitsConfig`), with the rest of the configuration.
- **Dependencies flow one way:** `interfaces` → `demo` → the core. The core never imports `demo/`, and `tests/unit/test_architecture.py` checks it as it checks `interfaces/`.
- The tests follow the source: `tests/unit/demo/`.

## Alternatives considered
- **`deploy.py` at the top, next to `limits.py`:** one file less to move, but the top of the package would keep mixing the RAG with the demo's plumbing, and more of it is coming (usage metrics, Phase 4a step 5; uploads, Phase 4b).
- **`deploy.py` in `interfaces/`:** it is not an interface. It reads paths and copies files, and talks to nobody (ADR 0012).
- **A `hosting/` package for `deploy.py` alone:** the limits and the deployment serve the same thing, the public demo, and the docs call it "the demo".

## Consequences
- Reading `src/homerag/` shows the pipeline; the demo's code is one folder away.
- A new module states which side it is on: a pipeline step goes at the top, anything else in a subpackage.
- `homerag.limits` is now `homerag.demo.limits`: four imports changed, nothing else.
