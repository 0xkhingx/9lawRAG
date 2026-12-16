"""Dense (bi-encoder) retrieval, alone or fused with BM25 by reciprocal rank fusion (Phase 3).

    python experiments/dense_retrieval.py --model BAAI/bge-small-en-v1.5 --name dense_bge_small
    python experiments/dense_retrieval.py --model BAAI/bge-small-en-v1.5 --hybrid --name hybrid_bge_small
    python experiments/dense_retrieval.py --smoke 200            # quick local check: tiny corpus, writes nothing

Full-corpus embedding runs on Colab (see docs/colab.md); embeddings are cached in --cache-dir, never in git.
Writes results/<name>/metrics_<split>.json and per_question_<split>.csv.
"""
import argparse
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ninelawrag.evaluation import evaluate, load_questions, print_metrics, write_results  # noqa: E402
from ninelawrag.retrieval import BM25, STOPWORDS, Dense, load_chunks, rrf  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default="eval/questions.jsonl")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="required for --split test (CLAUDE.md: tune on dev only)")
    ap.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--hybrid", action="store_true", help="fuse with BM25 (stopwords) by RRF")
    ap.add_argument("--rrf-c", type=int, default=60)
    ap.add_argument("--depth", type=int, default=100, help="candidates taken from each retriever before fusion")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--cache-dir", default=str(ROOT / "embeddings"))
    ap.add_argument("--smoke", type=int, default=0, help="embed only gold chunks + N others, print, write nothing")
    ap.add_argument("--name", default=None)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        ap.error("the test split is for final numbers: pass --final")
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    qs = load_questions(ROOT / args.questions, args.split)
    chunks = load_chunks()
    if args.smoke:
        gold = {g for q in qs for g in q["gold"]}
        others = [c for c in chunks if c["id"] not in gold]
        chunks = [c for c in chunks if c["id"] in gold] + random.sample(others, args.smoke)

    t0 = time.time()
    dense = Dense(chunks, args.model, cache_dir=args.cache_dir, batch_size=args.batch_size)
    embed_seconds = round(time.time() - t0, 1)
    if args.hybrid:
        bm25 = BM25(chunks, stopwords=STOPWORDS)

        def search(q):
            return rrf([[s for s, _ in dense.search(q, args.depth)], [s for s, _ in bm25.search(q, args.depth)]],
                       k=max(10, args.k), c=args.rrf_c)
    else:
        def search(q):
            return [s for s, _ in dense.search(q, max(10, args.k))]

    rows = evaluate(search, qs, k=args.k)
    info = {"device": dense.device, "n_chunks": len(chunks), "n_truncated_chunks": dense.n_truncated,
            "max_seq_length": dense.model.max_seq_length, "embed_seconds": embed_seconds}
    print(info)
    if args.smoke:
        print("smoke run (tiny corpus, numbers not comparable): nothing written")
        from ninelawrag.evaluation import aggregate
        print_metrics(aggregate(rows))
        return
    name = args.name or ("hybrid_" if args.hybrid else "dense_") + args.model.split("/")[-1]
    print_metrics(write_results(ROOT / "results" / name, args.split, vars(args), rows, len(qs), **info))


if __name__ == "__main__":
    main()
