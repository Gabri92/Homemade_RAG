# ADR 0014 — Hosting the demo on Hugging Face Spaces, free CPU tier

- **Date:** 2026-11-30
- **Status:** accepted

## Context
Phase 4a, step 6: the web chat (ADR 0011) goes on a public URL, within the cost and abuse limits of ADR 0013. The roadmap left the choice of platform to this step.

What the server has to run:
- **bge-m3 on CPU, for the question only.** The indexes are built offline (step 2), so the server embeds one short question per answer. The model has about 2.3 GB of weights, so the host needs at least 4 GB of RAM.
- **The curated documents' files:** each index and `book.json`, a few MB in all.
- **Gradio**, with the `HOMERAG_*` limits and the demo's API key as secrets.

Measured on the author's machine with the CPU only (2026-11-30, four questions, five rounds each):

| torch threads | Model load | One question embedded (median) |
|---|---|---|
| 2 | 2.4 s | 110 ms |
| 8 | 1.9 s | 68 ms |

Retrieval over a few hundred vectors takes under a millisecond. Generation by the API takes 1.9–3.8 s per answer on average in the exercise-science eval runs. On a CPU host an answer therefore takes about 2–4 s, close to what it takes locally with the GPU: the host needs RAM, not a GPU.

Platforms compared. Prices are from the providers' pages and third-party summaries read on 2026-11-30. They are approximate and must be checked before paying for anything.

| | RAM | Cost per month | Persistent disk | Notes |
|---|---|---|---|---|
| Hugging Face Spaces, CPU basic | 16 GB, 2 vCPU | free | no (paid add-on) | Gradio SDK built in; sleeps after 48 h with no visit |
| Hugging Face Spaces, CPU upgrade | more | about $22 | no (paid add-on) | does not sleep |
| Fly.io, shared-cpu-4x | 4 GB | about $27, plus the volume | yes, about $0.15/GB | Docker; no free tier |
| Render | 4 GB | about $85, plus the disk | yes, paid instances only | |
| Railway | usage-based | about $40 for the RAM alone | yes | figures from third parties |

## Decision
- **Hugging Face Spaces, free CPU basic hardware, Gradio SDK.** It costs nothing, has four times the RAM the model needs, and runs Gradio natively.
- **No persistent storage at first.** The usage ledger (`HOMERAG_LEDGER`) lives on the Space's ephemeral disk. It still enforces the daily budget between restarts, and `homerag chat` prints the total spent so far when it starts, so a reset shows in the Space's logs. The **total** cap is the spending limit on the `homerag-demo` key in the Anthropic console ($10 a month), the fallback that ADR 0013 foresaw. Paid storage is added if traffic makes a reset costly.
- **Secrets only in the Space's settings:** `ANTHROPIC_API_KEY` (the `homerag-demo` key) and the `HOMERAG_*` limits. Nothing about them is committed.
- **Only openly licensed files are deployed.** The Space receives the code, `configs/`, and each curated document's `book.json` and index. A check on the list of deployed files refuses anything from the reference book: its `data/` folders, the `data/cache/llm/` answers, and `*.epub`/`*.pdf`. The extracted text is published with the attribution of ADR 0010.
- **Cold start kept short before it is optimized further:**
  - bge-m3 is downloaded when the Space is built (`preload_from_hub` in the Space's README), not each time it wakes;
  - the page opens at once, and the model loads in the background, so only the first question waits;
  - the real cold start is measured once the Space is online, before anything else is tried.
- **The visitor's address comes from the proxy.** Behind Hugging Face's proxy every request comes from the proxy's address, so the per-visitor limits read the client address from the forwarding header that the proxy sets (ADR 0013, Consequences).

## Alternatives considered
- **Hugging Face Spaces with persistent storage from the start** (reported at about $5 a month for 20 GB; the offer seems to be moving to storage buckets): the total budget would survive restarts. It is not needed while the console limit caps the total, and the console limit is needed anyway.
- **Hugging Face CPU upgrade, or Fly.io with an always-on machine:** no sleep and no cold start. The cost is about $22–27 a month, paid even when nobody uses the demo, which is more than the demo's whole question budget.
- **Render, Railway:** more expensive for 4 GB of RAM, with nothing the Space lacks for this use.
- **An embedding API or a quantized bge-m3**, so the host needs less RAM and starts faster: either one changes the vectors, so it is an experiment on the golden set (CLAUDE.md rule 2), and maybe a new dependency. To be tried only if the measured cold start calls for it.

## Consequences
- The first visitor after 48 hours without visits waits for the Space to wake. The wait is estimated at under a minute with the model in the image, and it is measured after deployment.
- A restart (sleep, new secrets, a new version) resets the ledger, so the total budget in the app starts again from zero. The console's monthly limit still holds, and the daily budget limits each day.
- Hugging Face sees the visitors' requests, as any host would. The privacy notice names it, together with the 30-day retention of the API data.
- Still to build for step 6: the Space's entry point and README, the list of deployed files and its check, the forwarded client address, and the background model load. Each comes as its own change.

## Updates
- *2026-11-30:* the list of deployed files and its check are built: `homerag deploy-files` (`demo/deploy.py`, ADR 0015). The list is explicit: the code (`src/homerag/`, `pyproject.toml`, `uv.lock`), `configs/documents.yaml` and each listed document's experiment config, `book.json` and index, taken from the document list rather than written by hand, since the index folder's name changes with the config. The check refuses an ePub or PDF, anything under `data/cache/`, a `.env` file, the reference book's `book.json` and index (from `configs/experiments/baseline.yaml`) even when the document list names them, any other file under `data/`, and any path outside the project. It runs on the whole list before a file is copied, into an empty folder, with an `ATTRIBUTION.md` for the documents (ADR 0010).
- *2026-11-30:* the Space's own files are in `space/`, copied to its root by `homerag deploy-files`:
  - `README.md`: the settings in its front-matter (`sdk: gradio`, the locked Gradio version, Python 3.12) and the public page. `preload_from_hub` downloads only the bge-m3 files that sentence-transformers reads, plus `model.safetensors` from the model's conversion pull request, which transformers prefers to `pytorch_model.bin`.
  - `app.py`: `homerag chat --host 0.0.0.0`. The chat listens on every address only there; locally it stays on 127.0.0.1. The project is not pip-installed: the Space installs `requirements.txt` on its own, so `app.py` puts `src/` on the import path.
  - `requirements.txt`: `uv export` of `uv.lock`, so the Space runs the locked versions, with torch's CPU build. A test fails when it no longer matches the lock.

  The deploy steps (create the Space, secrets, upload, logs, cold start) are in `docs/hosting.md`.
- *2026-11-30:* **the free tier is ZeroGPU now.** Hugging Face no longer runs free Gradio Spaces on CPU basic: CPU basic needs a PRO account, and a free Gradio Space gets ZeroGPU hardware (a share of a GPU lent to `@spaces.GPU` functions, with a daily GPU quota per visitor). The demo stays free, on ZeroGPU. The app still runs as decided above: it never calls a `@spaces.GPU` function, so it never asks for the GPU or spends a visitor's quota. bge-m3 embeds the question on the CPU, and the answer comes from the API. What ZeroGPU changes:
  - **torch comes with the image.** The ZeroGPU image already has torch 2.13.0 (CUDA build), and the build installs `requirements.txt` with `torch<=2.13.0`, `gradio[oauth,mcp]` and `spaces` added. A `torch==` line in `requirements.txt` must be exactly one of the supported versions (2.8.0 to 2.13.0): a `+cpu` build or a platform marker is refused before the build starts. So `space/requirements.txt` is exported without torch (`uv export --no-emit-package torch`), and the lock pins torch 2.13.0 on Linux (CPU build), so CI tests the version the Space runs. Windows keeps its CUDA build.
  - **One `@spaces.GPU` function is declared, never called.** ZeroGPU stops an app that declares none (`No @spaces.GPU function detected during startup`), so `space/app.py` declares a placeholder when the `spaces` package is there (the Space's build installs it; it is not a project dependency). `device: auto` finds CUDA unusable on ZeroGPU outside a GPU function and falls back to the CPU, as intended. First start on the private Space: models ready in 9.6 s.
  - **pydantic is capped.** gradio's `mcp` extra requires pydantic 2.12.x at most, so the lock is constrained to `pydantic<=2.12.5` (`[tool.uv] constraint-dependencies`), or the Space's build cannot resolve.
- *2026-12-01:* **privacy notice completed before the public post.** The Space's README has a "Privacy" section that names the controller and a contact, the purposes and legal bases (answering the question; legitimate interest for the per-visitor limits), what is kept and for how long, the transfer to Anthropic and Hugging Face in the US, and the visitor's rights, including a complaint to the data protection authority. The chat links it at the bottom of the page (moved there from under the question box, where it got in the way), with a line asking visitors not to enter personal or health data. Whether Hugging Face's logs hold visitors' IPs was not checked: the notice says that its technical logs may, under its own policy. Revisit the notice before anything stores visitors' data (the 👍/👎 opt-in of step 5, uploads in Phase 4b).
