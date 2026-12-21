# 9lawRAG

Question answering over Nigerian legislation. It answers only from the law's text and cites every claim to a section.

**Corpus:** 1999 Constitution (as amended), Nigeria Data Protection Act 2023, Labour Act, Electoral Act 2026, CAMA 2020, and the Business Facilitation Act 2022 (which amends CAMA). Sources and versions are in `data/SOURCES.md`.

## Retrieval results (dev split)

127 hand-checked questions (direct, plain English, Pidgin, multi-section, unanswerable), split into dev and test. The table is for the 36 answerable dev questions; one question is about 3 points.

| Retriever | hit@5 | MRR@10 |
|---|---|---|
| BM25 | 0.67 | 0.47 |
| BM25 + stopwords | 0.75 | 0.50 |
| Dense bge-base-en-v1.5 | 0.92 | 0.81 |
| **Hybrid BM25 + bge-base (RRF) + cross-ref expansion** (chosen) | **0.94** | **0.81** |
| Hybrid + bge-reranker-base | 0.89 | 0.83 |

The rerankers lost questions on Pidgin and acronyms, so the chosen pipeline has none. Full table, findings and hard cases: `docs/phase3-retrieval.md`. The configuration was frozen before the test split was scored.

## Layout

| Path | What |
|---|---|
| `src/` | Parser (PyMuPDF), retrieval, generation pipeline |
| `data/processed/sections.jsonl` | One record per section, with chapter, part and cross-references |
| `eval/questions.jsonl` | Questions with gold sections |
| `experiments/` | BM25, dense and generation eval scripts |
| `results/` | Metrics per run |
| `api/main.py` | FastAPI service |
| `web/` | Next.js frontend: answers with clickable citations beside the statute text |
| `docs/PLAN.md` | Build plan and progress |

## Run

```
pip install -e ".[ml,api,dev]"
pytest
python experiments/bm25_baseline.py
```

Dense runs used a Colab T4: `docs/colab.md`.
