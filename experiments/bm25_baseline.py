"""BM25 retrieval baseline (Phase 3).

    python experiments/bm25_baseline.py --questions eval/questions.jsonl --split dev
    python experiments/bm25_baseline.py --split test --final   # final reported numbers only

Writes results/<name>/metrics.json and per_question.csv.
"""
import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ninelawrag.evaluation import evaluate, load_questions, print_metrics, write_results  # noqa: E402
from ninelawrag.retrieval import BM25, STOPWORDS, load_chunks  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default="eval/questions.jsonl")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="required for --split test (CLAUDE.md: tune on dev only)")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--k1", type=float, default=1.5)
    ap.add_argument("--b", type=float, default=0.75)
    ap.add_argument("--stopwords", action="store_true", help="drop English function words")
    ap.add_argument("--name", default="bm25_baseline")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        ap.error("the test split is for final numbers: pass --final")
    random.seed(args.seed)  # nothing random yet; kept for the experiment convention

    qs = load_questions(ROOT / args.questions, args.split)
    if not any(q["gold"] for q in qs):
        sys.exit(f"no answerable {args.split} questions in {args.questions}")
    bm25 = BM25(load_chunks(), k1=args.k1, b=args.b, stopwords=STOPWORDS if args.stopwords else frozenset())
    rows = evaluate(lambda q: [sid for sid, _ in bm25.search(q, k=max(10, args.k))], qs, k=args.k)
    print_metrics(write_results(ROOT / "results" / args.name, args.split, vars(args), rows, len(qs)))


if __name__ == "__main__":
    main()
