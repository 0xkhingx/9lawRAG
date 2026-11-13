# CLAUDE.md

Ground rules for working in this repo. Read this before making changes.
The full build plan is in `docs/PLAN.md`; check it to see which phase we're in.

## What this project is

A question-answering tool over Nigerian legislation (the 1999 Constitution as amended,
plus a small set of acts). It retrieves the relevant sections, answers only from them,
and cites every claim to a specific section. It is a portfolio project, so the
evaluation and the write-up matter as much as the working product.

The tool provides legal information, not legal advice. Never remove or weaken the
disclaimer in the UI or API responses.

## Repo layout

```
data/
  raw/            # source PDFs (see data/SOURCES.md for where each came from)
  processed/      # sections.jsonl and other parsed outputs
eval/
  questions.jsonl # the eval set
src/ninelawrag/   # library code: parsing, retrieval, generation
experiments/      # runnable experiment scripts (one per experiment)
results/          # metrics and small outputs from experiment runs
api/              # FastAPI service
web/              # Next.js frontend
docs/             # PLAN.md, case study drafts, design notes
tests/
```

## Core conventions

- **Chunk by legal structure, never by token count.** One chunk per section. If a
  section is too long for the embedding model, split it at subsection boundaries and
  prepend the act, chapter and section heading to every piece.
- **Experiments are `.py` scripts in `experiments/`, not notebooks.** Each script takes
  its config from the command line or a YAML file, sets random seeds, and writes its
  metrics to `results/<experiment_name>/` as JSON or CSV.
- **Never commit embedding vectors, model weights or vector database files.** They go
  to Google Drive or Qdrant Cloud. `.gitignore` must cover them.
- **Scripts must run both locally (CPU) and on Colab (GPU).** Detect the device; don't
  hardcode `cuda`. Heavy runs (full-corpus embedding, reranking) happen on Colab.
- **Don't change the chunk schema or eval format without asking.** Downstream code
  and existing results depend on them.
- Small, focused commits with clear messages. Run `pytest` before committing.

## Chunk schema (`data/processed/sections.jsonl`, one JSON object per line)

```json
{
  "id": "constitution-1999:s35",
  "act_id": "constitution-1999",
  "act": "Constitution of the Federal Republic of Nigeria 1999 (as amended)",
  "chapter": "IV",
  "chapter_title": "Fundamental Rights",
  "part": null,
  "section": "35",
  "section_title": "Right to personal liberty",
  "piece": null,
  "text": "...",
  "cross_refs": ["constitution-1999:s45"],
  "source_file": "data/raw/constitution-1999.pdf",
  "source_pages": [23, 24]
}
```

`piece` is null for whole sections, or e.g. `"1/2"` when a long section was split.
IDs use the form `<act_id>:s<section>`; subsections, when needed, as `s35(4)`.
Schedules use `<act_id>:sch<N>-p<part>` (e.g. `constitution-1999:sch2-p1` = Second Schedule,
Part I) or `<act_id>:sch<N>` when the schedule has no parts (an act with one unnumbered
SCHEDULE uses `sch1`); the preamble is `<act_id>:preamble`.
For these, `chapter` holds the schedule name ("Second Schedule"), `section` holds the id suffix,
and table rows are written as `cell | cell | cell`.

## Eval set (`eval/questions.jsonl`)

```json
{
  "id": "q001",
  "question": "How long can police hold someone before taking them to court?",
  "type": "plain",
  "gold": ["constitution-1999:s35"],
  "split": "test",
  "notes": ""
}
```

- `type` is one of: `direct`, `plain`, `pidgin`, `multi_section`, `unanswerable`.
- `gold` is empty for `unanswerable` questions.
- **Tune only on `split: "dev"`.** The `test` split is for final reported numbers.
  Never look at test failures to adjust prompts, retrieval settings or thresholds.
- Every question's gold sections must be verified by hand against the source text.

## Legal content rules

- Never invent or paraphrase statutory text inside `text` fields. It must match the
  source PDF (cleaned of headers, footers and page numbers only).
- Record which version of each act we use in `data/SOURCES.md`. If an amendment is
  found later, note it there and flag affected eval questions.
- Generated answers must cite sections that were actually retrieved. If retrieval
  finds nothing relevant, the answer is a refusal, not a guess.

## Metrics

- Retrieval: recall@5 and MRR, per question type as well as overall.
- Generation: faithfulness, citation accuracy, correct refusal rate.
- When using an LLM as judge, also record the hand-checked sample and the
  judge-human agreement rate.
