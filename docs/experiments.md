# Pipeline experiments

How the pipeline changes, one experiment at a time (`roadmap.md`, Phase 5 onwards). Every experiment gets a section here, whether it is kept or not, with three parts:

1. **Architecture change**: a diagram before and a diagram after.
2. **Why**: the problem measured in the previous best run, and the hypothesis.
3. **Eval comparison**: the golden set of the reference book, base run against candidate run, per category and per question, then the decision. Experiments are decided on the book (the author's choice, 2026-12-23); the exercise-science set is not run for them.

Only numbers, category names and question ids: no text from the reference book.

## Starting point: the baseline

```mermaid
flowchart LR
  subgraph Offline
    B[book.json] --> C["Chunker: fixed<br/>500 tokens, overlap 50<br/>across sections"]
    C --> E[Embedder bge-m3] --> I[(Vector index)]
  end
  subgraph Question
    Q[Question] --> G[Language gate] --> QE[Embedder bge-m3] --> R["Dense retrieval<br/>top 5"]
    R --> L["Claude<br/>answer with citations"]
  end
  I --> R
```

Config: `configs/experiments/baseline.yaml` (book), `exercise-science-baseline.yaml` (demo document).

| | Book | Exercise science (generated, hand-written) |
|---|---|---|
| hit@5 | 0.77 | 0.93, 1.00 |
| recall@5 | 0.73 | 0.89, 0.93 |
| MRR | 0.61 | 0.75, 0.76 |

What it misses is listed in `roadmap.md`, "Review before starting".

## 5.1 Structure-aware chunking

**Status:** not kept (2026-12-23). The baseline stays.

### Architecture change

One box changes: the chunker. Index, retrieval, prompt and judge stay as they are.

Before (`fixed`): windows over the running text, so a chunk may cover several sections and cut a table.

```mermaid
flowchart LR
  B[book.json] --> T["Running text of<br/>all included sections"] --> W["Windows of 500 tokens,<br/>overlap 50"] --> I[(Index)]
```

After (`sections`): one section at a time, whole blocks packed up to the same size.

```mermaid
flowchart LR
  B[book.json] --> S["Each included section"] --> K{"Block over<br/>500 tokens?"}
  K -- no --> P["Pack whole blocks<br/>up to 500 tokens"] --> I[(Index)]
  K -- "yes, text" --> W["Windows of 500 tokens,<br/>overlap 50"] --> I
  K -- "yes, table" --> TB["Keep the table whole"] --> I
```

Configs: `structure-chunking.yaml` and `exercise-science-structure-chunking.yaml`.

### Why

60% of the baseline chunks on the book, and 81% on the exercise-science document, cover two or more sections, which dilutes their vectors. Tables can be cut in two. Both documents often find the right section only at rank 2–4. Hypothesis: one section per chunk and intact tables improve `table` and `factual`, and the ranking.

### Eval comparison

| | Book | Exercise science, generated | Exercise science, hand-written |
|---|---|---|---|
| Base run | `20261126-152611` | `20261223-113802` | `20261223-113854` |
| Candidate run | `20261223-113721` | `20261223-113821` | `20261223-113912` |
| hit@5 | 0.77 → 0.77 | 0.93 → 0.85 | 1.00 → 0.86 |
| recall@5 | 0.73 → 0.71 | 0.89 → 0.80 | 0.93 → 0.79 |
| MRR | 0.61 → 0.57 | 0.75 → 0.72 | 0.76 → 0.69 |
| Index chunks | 403 → 550 | 279 → 481 | 279 → 481 |
| Median words per chunk | 373 → 269 | 330 → 161 | 330 → 161 |

MRR by category, the ones the experiment was meant for:

| | Book | Exercise science, generated |
|---|---|---|
| `table` | 0.25 → 0.30 | 1.00 → 0.78 |
| `factual` | 0.67 → 0.57 | 0.71 → 0.68 |

Questions whose MRR changed:

| Set | Better | Worse |
|---|---|---|
| Book | q-009, q-021, q-024 (found now), q-039 | q-005, q-010, q-015, q-016, q-019 (lost) |
| Generated | q-006, q-008, q-014, q-015, q-027 | q-005, q-007 (lost), q-013 (lost), q-016, q-020, q-021 |
| Hand-written | none | q-103, q-109 (lost) |

The exercise-science numbers above are retrieval only, measured before the choice to decide on the book.

**Graded answers, book** (30 questions; base `20261223-114756`, candidate `20261223-114419`):

| Category | n | correct | declined |
|---|---|---|---|
| `multi_hop` | 4 | 0.88 → 0.75 | 0.00 → 0.00 |
| `conceptual` | 6 | 0.92 → 0.92 | 0.00 → 0.00 |
| `follow_up` | 3 | 0.50 → 0.33 | 0.33 → 0.33 |
| `factual` | 8 | 0.88 → 0.69 | 0.00 → 0.25 |
| `table` | 5 | 0.30 → 0.40 | 0.60 → 0.60 |
| `out_of_scope` | 4 | 1.00 → 1.00 | 1.00 → 1.00 |
| all | 30 | 0.77 → 0.70 | 0.27 → 0.33 |

faithful 0.97 → 1.00. Cost per run 1.14 → 0.89 USD: shorter chunks make shorter prompts.

| Better | Worse |
|---|---|
| q-021 (partial → correct, rank 4 → 2) | q-004 (partial → incorrect), q-010 (rank 1 → 4), q-012, q-013, q-017 (each correct → partial) |

### Decision

Not kept: the two categories it was meant for moved apart (`table` up by one question's half point, `factual` clearly down), and the total fell. Several of the lost points are answers that now miss part of a list or a figure: a likely reading, not verified, is that a chunk of one short section gives the model less context than a 500-token window. The chunks also lack their section title, and many are very short (above all on the exercise-science document, 45 of 481 under 50 words). Merging short sections, or prefixing the section path, would each be a separate experiment.

The `sections` strategy stays in the code, unused by the baseline: 5.6 and 5.7 build on chunks that stay inside one section.
