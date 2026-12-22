# Phase 3: retrieval results (dev split)

Dev split: 43 questions, 36 answerable (7 unanswerable are not scored for retrieval). One question is
about 3 points, so differences of one or two questions are noise. Sections are the unit: a section
scores as its best piece. Runs: `results/<name>/metrics_dev.json`; GPU runs on a Colab T4.

| run | hit@5 | all@5 | MRR@10 | plain | pidgin | multi all@5 | context all (size) |
|---|---|---|---|---|---|---|---|
| BM25 | 0.67 | 0.56 | 0.47 | 0.36 | 0.29 | 0.43 | |
| BM25 + stopwords | 0.75 | 0.64 | 0.50 | 0.45 | 0.57 | 0.43 | |
| dense bge-small | 0.92 | 0.81 | 0.76 | 0.82 | 0.86 | 0.43 | |
| dense bge-base | 0.92 | 0.81 | 0.81 | 0.73 | 1.00 | 0.43 | |
| dense e5-base | 0.86 | 0.75 | 0.78 | 0.82 | 0.86 | 0.43 | |
| hybrid bge-base (RRF) | 0.94 | 0.86 | 0.81 | 0.91 | 0.86 | 0.57 | |
| hybrid e5-base | 0.92 | 0.86 | 0.74 | 0.82 | 0.86 | 0.71 | |
| **hybrid bge-base + expand 2** | 0.94 | 0.86 | 0.81 | 0.91 | 0.86 | 0.57 | **0.89 (6.7)**; multi 0.71 |
| hybrid bge-base + bge-reranker-base | 0.89 | 0.83 | 0.83 | 0.82 | 0.71 | 0.71 | |
| hybrid bge-base + ms-marco-MiniLM | 0.86 | 0.81 | 0.79 | 0.73 | 0.71 | 0.71 | |
| hybrid bge-base + bge-reranker + expand 2 | 0.89 | 0.83 | 0.83 | 0.82 | 0.71 | 0.71 | 0.83 (7.3) |

## Findings

- **Stopwords matter for BM25 here.** The oath schedules are first person ("I, ..., do solemnly swear"),
  so "my"/"me" questions retrieved them. Removing function words: 0.67 -> 0.75 hit@5.
- **Dense retrieval closes the vocabulary gap.** "lock me up" vs *detained*, "sack" vs *terminate*,
  Pidgin phrasing: plain 0.45 -> 0.73-0.91, Pidgin 0.57 -> 0.86-1.00. Direct questions were already
  1.00 with BM25 (they echo statutory wording; see the eval caveat below).
- **Cross-reference expansion fixes amendment questions.** q091 (can the board increase issued share
  capital?) needs CAMA s127 and the BFA 2022 amendment that rewrote it; s127's back-link brings the
  amendment in. Cost: context grows from 5 to 6.7 sections on average. It cannot help where the link is
  not a section reference: q088 needs s6(6)(c) (Chapter II non-justiciable) next to s18.
- **Rerankers did not pay off.** Both cross-encoders lose hit@5 (0.94 -> 0.89/0.86), mostly Pidgin and
  acronyms: they push Electoral Act s47 out of the top 5 for "BVAS" questions (the Act says "Bimodal
  Voter Accreditation System"). They gain two multi-section questions. Net -1 question with extra
  latency, so the chosen pipeline has no reranker.
- **Truncation.** 17 chunks exceed the 512-token encoder limit, all schedule forms and lists
  (Electoral Act petition forms with dotted fill-in lines, the LGA list, CAMA account templates). None is
  gold on dev. Fix: pack pieces by tokenizer count instead of the 350-word proxy in `parsing.py`.

## Hard cases (for "where it fails")

- q041 "Can I be treated unfairly because my parents were not married when I was born?" -> s42(2) says
  "circumstances of his birth". No retriever gets it.
- q073 Pidgin "My oga wan sack me, how much notice..." -> Labour Act s11: found by dense alone, lost by
  hybrid (BM25 noise from CAMA).
- q102 "Is buying votes an offence, and can the offender stand for election afterwards?" -> needs both
  s22 (10-year ban) and s125 (bribery); one of the two usually drops out.

## Eval caveat

Direct questions score 1.00 everywhere: they were drafted from the statute text and share its wording.
Plain and Pidgin questions are the meaningful comparison.

## Chosen configuration (frozen before the test split)

Hybrid BM25 (stopwords) + bge-base-en-v1.5, RRF c=60, depth 100, top 5 plus up to 2 cross-referenced
sections per top section (`--model BAAI/bge-base-en-v1.5 --hybrid --expand 2`).

## Test split (final, run once)

Run once on 2026-12-22 (Colab T4) with the frozen configuration above; nothing was changed afterwards.
71 answerable test questions (13 unanswerable not scored for retrieval). Runs: `results/<name>/metrics_test.json`.

| run | hit@5 | all@5 | MRR@10 | direct | plain | pidgin | multi hit@5 | context all (size) |
|---|---|---|---|---|---|---|---|---|
| BM25 | 0.65 | 0.58 | 0.49 | 0.86 | 0.43 | 0.50 | 0.79 | |
| BM25 + stopwords | 0.69 | 0.62 | 0.54 | 0.86 | 0.57 | 0.50 | 0.79 | |
| **hybrid bge-base + expand 2** | **0.80** | 0.73 | 0.68 | 0.95 | 0.71 | 0.57 | 0.93 | 0.77 (6.9) |

Dev said 0.94; test says 0.80. The gain over BM25 holds (+0.15 hit@5), but dev overstated it: with
36 dev questions one question is ~3 points, and the configuration was picked as the best of 11 dev runs.

- **Pidgin is the weak spot: 0.57** (dev 0.86, 14 test questions). Misses include "How old person suppose
  be before e fit run for President?" (s131) and "I fit tell company make dem delete my information?"
  (NDPA s34). Dev Pidgin looked solved; test shows it is not.
- **Plain-language misses are vocabulary gaps** again: "cutting staff ... who should they let go first"
  (Labour Act s20, redundancy), "help a blind person vote" (Electoral Act s54), "16-year-old ... director"
  (CAMA s283).
- Direct questions are near ceiling (0.95), as on dev, because they echo the statute's wording.

These failures were read for this write-up only. Any change they suggest needs a fresh question set to
measure it, not this test split.
