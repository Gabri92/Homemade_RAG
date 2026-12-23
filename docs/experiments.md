# Pipeline experiments

How the pipeline changes, one experiment at a time (`roadmap.md`, Phase 5 onwards). Every experiment gets a section here, whether it is kept or not, with three parts:

1. **Architecture change**: a diagram before and a diagram after.
2. **Why**: the problem measured in the previous best run, and the hypothesis.
3. **Eval comparison**: both golden sets, base run against candidate run, per category and per question, then the decision.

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
