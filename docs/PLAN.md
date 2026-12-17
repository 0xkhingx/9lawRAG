# Build Plan: Nigerian Legislation Q&A

A retrieval-augmented Q&A tool over Nigerian legislation that answers only from the
law's text and cites every claim to a specific section. Roughly 5–6 weeks part-time.

Each phase has a "done when" line. Don't start the next phase until it's met.

---

## Phase 1: Scope and corpus (week 1)

Corpus: the 1999 Constitution (as amended) plus 4–5 acts people actually ask about.
Final list: Nigeria Data Protection Act 2023, Labour Act, Electoral Act 2026 (replaced the 2022 Act), CAMA 2020, Business Facilitation (Miscellaneous Provisions) Act 2022 (amends CAMA).

- [x] Download current amended versions; record source and version in `data/SOURCES.md`
- [x] Inspect each PDF's layout (headers, footers, marginal notes, columns)
- [x] Write the parser (PyMuPDF), starting with the Constitution
- [x] Split on section boundaries; capture chapter, part, section, title
- [x] Extract cross-references ("subject to section 45", etc.) into `cross_refs`
- [x] Split over-long sections at subsection boundaries, with headings prepended
- [x] Unit tests for the parser on known tricky sections
- [ ] Hand spot-check ~30 random chunks against the PDFs (automated pass done: `experiments/spotcheck_chunks.py`, seed 13 — text matches, no truncation/merging, metadata reviewed; one chapter-title wrap bug fixed. Visual check against the PDFs: `results/spotcheck_chunks/checklist.md`)

**Done when:** `data/processed/sections.jsonl` covers every act, and the spot-check
finds no merged, truncated or mislabelled sections.

## Phase 2: Evaluation set, before the system (weeks 1–2)

Write 100–150 questions with verified gold section references. LLM drafting is fine;
every question gets checked by hand.

- [x] Direct questions
- [x] Plain-language phrasings
- [x] Pidgin phrasings
- [x] Multi-section and cross-reference questions
- [x] Unanswerable questions (outside the corpus)
- [x] Split into dev (~40) and test (rest), balanced across types

**Done when:** `eval/questions.jsonl` is complete, verified, and split.

Status: 127 drafted in `eval/questions.draft.jsonl` (gold checked against chunk text, dev/test split
stratified by type). Hand check in `eval/review.md`; ticked rows go to `questions.jsonl` via
`python eval/review.py promote`. All 127 approved by the owner on 2026-12-16 and promoted.

## Phase 3: Retrieval experiments (weeks 2–3)

Measure every stage with recall@5 and MRR, overall and per question type.

- [x] BM25 baseline
- [x] Dense embeddings (BGE or E5 via sentence-transformers) — Colab
- [x] Hybrid retrieval with reciprocal rank fusion
- [x] Cross-encoder reranker on top — Colab
- [x] Cross-reference expansion: fetch sections that retrieved sections point to;
      measure the effect on multi-section questions
- [ ] Stretch: fine-tune the embedding model if plain-language/Pidgin recall is weak

**Done when:** a comparison table of all variants exists in `results/`, and one
configuration is chosen (on dev) for Phase 4.

## Phase 4: Generation and faithfulness (weeks 3–4)

- [x] Prompt: answer only from retrieved sections, cite each claim, refuse when
      nothing relevant is retrieved (`generation.py`; citations outside the context become refusals)
- [ ] Faithfulness: is each claim supported by its cited section? (judge code in `judge.py`; needs a model)
- [x] Citation accuracy: are the cited sections the correct ones? (metric built; LLM numbers pending)
- [x] Correct refusal rate on unanswerable questions (metric built; LLM numbers pending)
- [ ] LLM-as-judge for scale; hand-check a sample and report agreement rate (agreement/kappa built)
- [ ] Final numbers on the test split

**Done when:** all three metrics are reported on test, with judge agreement.

Status: no model API budget yet. Everything except `generation.LLM.complete()` is built and tested; a
model-free extractive baseline (`--backend extractive`) runs end to end and gives refusal and citation
numbers to compare an LLM against. A free route: a small open model (e.g. 7-8B, 4-bit) on the Colab GPU.

## Phase 5: The product (weeks 4–5)

- [x] FastAPI service wrapping the pipeline (`api/main.py`)
- [ ] Vector store: Qdrant (local Docker or Qdrant Cloud) or pgvector
- [x] Next.js frontend; every citation clickable, opening the section text beside
      the answer (`web/`; references and design notes in `web/README.md`)
- [x] Clear "information, not legal advice" notice (every API response and every answer in the UI)
- [ ] Deployed and publicly reachable

**Done when:** someone else can ask a question and verify the answer from the cited
text without help.

## Phase 6: Case study (weeks 5–6)

- [ ] Headline numbers first (retrieval accuracy, faithfulness rate)
- [ ] Retrieval comparison table
- [ ] Why structure-aware chunking and cross-reference expansion matter
- [ ] "Where it fails": real examples (amended sections, vague questions, long
      cross-reference chains)
- [ ] README with setup instructions that work from a clean clone

**Done when:** published and linked from the portfolio.

---

## Workflow

Build locally with Claude Code. GPU jobs run on Colab: clone the repo, run the
experiment script, push metrics back to `results/`, and pull locally to analyze.
Embedding vectors go to Drive or Qdrant Cloud, never into Git.
