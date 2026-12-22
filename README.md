# 9lawRAG

Question answering over Nigerian legislation. It answers only from the law's text and cites every claim to a section.

**Corpus:** 1999 Constitution (as amended), Nigeria Data Protection Act 2023, Labour Act, Electoral Act 2026, CAMA 2020, and the Business Facilitation Act 2022 (which amends CAMA). Sources and versions are in `data/SOURCES.md`.

## Retrieval results

127 hand-checked questions (direct, plain English, Pidgin, multi-section, unanswerable), split into dev (43) and test (84). The configuration was chosen on dev, then scored on test once.

**Test split** (71 answerable questions), hit@5 = a correct section in the top 5:

| Retriever | hit@5 | MRR@10 | plain | Pidgin |
|---|---|---|---|---|
| BM25 | 0.65 | 0.49 | 0.43 | 0.50 |
| BM25 + stopwords | 0.69 | 0.54 | 0.57 | 0.50 |
| **Hybrid BM25 + bge-base (RRF) + cross-ref expansion** | **0.80** | **0.68** | **0.71** | **0.57** |

On dev the same pipeline scored 0.94; on test, 0.80. It still beats keyword search by 15 points, but Pidgin questions (0.57) are far from solved. Dev comparisons (three embedding models, two rerankers that made things worse), findings and the test misses: `docs/phase3-retrieval.md`.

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
