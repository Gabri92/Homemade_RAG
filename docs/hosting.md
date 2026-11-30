# Hosting the demo on Hugging Face Spaces

How to put the web chat on a public URL (Phase 4a, step 6; ADR 0014). The Space runs on free ZeroGPU hardware, with the Gradio SDK, and never uses the GPU (ADR 0014, update). It receives only the folder that `homerag deploy-files` prepares. These steps are done by hand, by the author. Nothing in the repository deploys, creates the Space or sets its secrets.

## What the Space receives

`uv run homerag deploy-files` checks the list and copies it into `build/space/` (`demo/deploy.py`, ADR 0015):

| In the Space | From the project | Why |
|---|---|---|
| `README.md` | `space/README.md` | The Space's settings (front-matter: `sdk: gradio`, `sdk_version`, `python_version`, `app_file`, `preload_from_hub` for bge-m3) and its public page: the document's attribution, the limits, the privacy notice |
| `app.py` | `space/app.py` | Entry point: `homerag chat --host 0.0.0.0`, with `src/` on the import path |
| `requirements.txt` | `space/requirements.txt` | The dependencies, exported from `uv.lock` without torch: ZeroGPU's image brings torch 2.13.0 |
| `src/homerag/`, `pyproject.toml`, `uv.lock` | the same | The code |
| `configs/documents.yaml` + each document's experiment config | the same | Which documents the chat offers, and how it answers on them |
| each document's `book.json` and index | `data/processed/...`, `data/index/...` | What the chat searches and cites |
| `ATTRIBUTION.md` | written from `configs/documents.yaml` | Title, author, source, license, changes, no endorsement (ADR 0010) |

The check refuses, before copying anything: an ePub or PDF, anything under `data/cache/`, a `.env` file, the reference book's `book.json` and index, and any other file under `data/`.

## Before the first deploy

1. **The demo's API key.** In the Anthropic console, the `homerag-demo` key is in its own workspace, with a **monthly spending limit of $10**: that limit is the total cap, since the Space has no persistent disk (ADR 0014).
2. **A Hugging Face account**, and an access token with write permission: huggingface.co → Settings → Access Tokens. A fine-grained token limited to the Space, once it exists, is the narrowest choice.
3. **The `hf` command**, installed as a tool outside the project, so it is not a project dependency:
   ```powershell
   uv tool install huggingface_hub
   ```
   ```powershell
   hf auth login
   ```
   Paste the token when asked. `hf auth whoami` shows the account.

   Tip: create a fine-grained token with write access to this one Space only, once it exists. A token limited this way can upload and read the Space's status and logs, but cannot touch the rest of the account.

## 1. Create the Space

huggingface.co → New → Space:
- **Owner and name:** for example `<your-user>/homerag-demo`. The URL becomes `https://huggingface.co/spaces/<your-user>/homerag-demo`.
- **SDK:** Gradio, blank template.
- **Hardware:** ZeroGPU (free). CPU basic is no longer free for Gradio Spaces: it needs a PRO account. The app never asks for the GPU: `app.py` declares one `@spaces.GPU` function only because ZeroGPU refuses to start an app without one, and never calls it. So visitors' GPU quota is not spent: bge-m3 runs on the CPU and answers come from the API.
- **Visibility:** private until the first check below is done, then public.

The Space starts with a placeholder README. The upload in step 3 replaces it.

## 2. Set the secrets

Space → Settings → **Variables and secrets** → **New secret**. Use *secrets*, not *variables*: variables are public. Each secret reaches the app as an environment variable.

| Secret | Value |
|---|---|
| `ANTHROPIC_API_KEY` | the `homerag-demo` key |
| `HOMERAG_DAILY_BUDGET_USD` | the daily budget, in USD |
| `HOMERAG_TOTAL_BUDGET_USD` | the total budget in USD (it starts again from zero at each restart: the console limit is the real total cap) |
| `HOMERAG_VISITOR_QUESTIONS_PER_DAY` | questions per visitor per day |
| `HOMERAG_MAX_QUESTION_CHARS` | longest question accepted |
| `HOMERAG_ENDS_ON` | optional: last day the demo answers (`YYYY-MM-DD`) |
| `HOMERAG_TRUSTED_PROXIES` | `1` to start with; checked in step 4 |

What each limit does: the README, "Quick start", and ADR 0013. Do not create secrets or variables with names the Space reserves (`SPACE_ID`, `CPU_CORES`, `MEMORY`, `OMP_NUM_THREADS`): the Space would not start.

## 3. Prepare and upload the files

From the project folder, on the commit you want to deploy:

1. Make sure each document's index is up to date:
   ```powershell
   uv run homerag index --config configs/experiments/exercise-science-baseline.yaml
   ```
2. Prepare the folder. It must be empty, so remove the previous one first:
   ```powershell
   Remove-Item -Recurse -Force build/space -ErrorAction SilentlyContinue
   ```
   ```powershell
   uv run homerag deploy-files
   ```
   It lists every file it copied. Under `data/` you should see only `data/processed/exercise-science/book.json` and the three files of `data/index/introduction-to-exercise-science-.../`. If it says `ERROR refused`, nothing was copied: fix what it names.
3. Upload the folder to the Space's root:
   ```powershell
   hf upload <your-user>/homerag-demo build/space . --repo-type space --commit-message "Deploy homerag vX.Y.Z"
   ```
   On later deploys, add `--delete "data/**"` so an old index folder whose name changed is removed from the Space:
   ```powershell
   hf upload <your-user>/homerag-demo build/space . --repo-type space --delete "data/**" --commit-message "Deploy homerag vX.Y.Z"
   ```

Each upload is a commit on the Space, which rebuilds and restarts it. The restart also resets the in-app ledger, so the total budget in the app starts again from zero.

## 4. Check the logs

Space → **Logs**, or from the terminal:
```powershell
hf spaces info <your-user>/homerag-demo
```
It shows the stage (`BUILDING`, `RUNNING`, `CONFIG_ERROR`, `BUILD_ERROR`, `RUNTIME_ERROR`) and, after an error, its message (`errorMessage`).
```powershell
hf spaces logs <your-user>/homerag-demo --build
```
```powershell
hf spaces logs <your-user>/homerag-demo
```
The first shows the build, the second the running app (`-f` follows it). `hf spaces wait <your-user>/homerag-demo` waits until the Space is running or has failed.

**Build** (the first time takes several minutes):
- `requirements.txt` installs. torch is already in ZeroGPU's image (2.13.0, with its `nvidia-*` packages): `Requirement already satisfied: torch<=2.13.0`. A `CONFIG_ERROR` about the torch version means `requirements.txt` names torch: regenerate it with the command at its top;
- bge-m3 is downloaded by `preload_from_hub`.

**Container**, at start:
- `Ledger data/usage/ledger.json: no spend yet, the total budget starts from zero`;
- `Chat on http://0.0.0.0:7860`;
- `device auto: CUDA is not usable, falling back to cpu` and `embedder BAAI/bge-m3 on cpu`: expected on ZeroGPU, the GPU is never asked for. Lines `Exception ignored in: <function BaseEventLoop.__del__ ...> ValueError: Invalid file descriptor: -1` come from ZeroGPU's start and are harmless. A stop with `No @spaces.GPU function detected during startup` means `app.py` lost its placeholder function;
- `Models for Introduction to Exercise Science for Fitness Professionals ready in N s`. **Write down N:** it is the models' part of a cold start. With the model preloaded it should be a few seconds (2–3 s were measured on a CPU, 9.6 s at the first start on ZeroGPU, ADR 0014). If it takes minutes, or the log shows bge-m3 files being downloaded, the preload missed a file: tell Claude which file.

**After your first question** from a normal browser:
- `A question came with K X-Forwarded-For entries`. K is the number of proxies in front of the chat. `HOMERAG_TRUSTED_PROXIES` must equal K: with 1 and K = 1 nothing changes. If K is different, set the secret to K (the Space restarts).
- No ZeroGPU quota message appears, even after several questions in a row from a browser that is not logged in to Hugging Face: the app never asks for the GPU.
- The answer's cost appears in the ledger. The usage page of the `homerag-demo` key in the Anthropic console shows the same call.

## 5. Measure the cold start

The Space sleeps after a while without visits. Once it is asleep, open its URL and time:
- how long until the page shows (the Space waking up);
- how long the first question waits (the models loading, the `ready in N s` line).

These numbers decide whether anything else is worth trying (ADR 0014: a smaller model or an embedding API is an experiment on the golden set). Record them in the roadmap, Phase 4a step 6.

## 6. Make it public

When the checks above pass: Settings → change visibility to **public**. The link is the demo.

## Updating the demo

Repeat step 3 from the new commit, then check the logs (step 4). New secrets or changed values take effect when the Space restarts. Settings → **Restart** restarts it without a new upload.
