"""End-to-end answer generation and its metrics (Phase 4): refusal rates, citation accuracy, faithfulness.

    python experiments/generation_eval.py --backend extractive --sweep 0.5,0.55,0.6,0.65,0.7,0.75
    python experiments/generation_eval.py --backend extractive --threshold 0.65
    python experiments/generation_eval.py --backend llm --judge   # once generation.LLM.complete is implemented
    python experiments/generation_eval.py --smoke 200 --model BAAI/bge-small-en-v1.5   # local check, writes nothing

Retrieval is the Phase 3 configuration (ninelawrag.pipeline). Writes results/<name>/metrics_<split>.json and
answers_<split>.jsonl. With --sweep, the extractive refusal threshold is chosen on this split (dev only).
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ninelawrag.evaluation import aggregate_generation, generation_score, load_questions  # noqa: E402
from ninelawrag.generation import LLM, Extractive, parse_answer  # noqa: E402
from ninelawrag.judge import faithfulness  # noqa: E402
from ninelawrag.pipeline import MODEL, Retriever, _body  # noqa: E402
from ninelawrag.retrieval import load_chunks  # noqa: E402


def run(backend, qs, contexts, judge=None, section_text=None):
    rows, answers = [], []
    for q in qs:
        ctx = contexts[q["id"]]
        res = parse_answer(backend.generate(q["question"], ctx), {c["id"] for c in ctx})
        row = {"id": q["id"], "type": q["type"], **generation_score(q, res)}
        if judge and not res["refused"]:
            row["faithfulness"], res["claims"] = faithfulness(q["question"], res["answer"], section_text, judge)
        rows.append(row)
        answers.append({"id": q["id"], "question": q["question"], "type": q["type"], "gold": q["gold"], **res,
                        "context": [c["id"] for c in ctx], "top_score": round(ctx[0]["score"], 4) if ctx else None})
    return rows, answers


def balanced(m):
    """Threshold selection target: mean of correct-refusal rate and answer rate on answerable questions."""
    o = m["overall"]
    return (o.get("correct_refusal", 0) + 1 - o.get("false_refusal", 1)) / 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default="eval/questions.jsonl")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="required for --split test (CLAUDE.md: tune on dev only)")
    ap.add_argument("--backend", choices=["extractive", "llm"], default="extractive")
    ap.add_argument("--threshold", type=float, default=0.6, help="extractive: refuse under this top cosine")
    ap.add_argument("--sweep", default="", help="extractive: comma-separated thresholds; keeps the best on this split")
    ap.add_argument("--judge", action="store_true", help="score faithfulness with an LLM judge (needs a backend)")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--cache-dir", default=str(ROOT / "embeddings"))
    ap.add_argument("--smoke", type=int, default=0, help="gold sections + N others only; print, write nothing")
    ap.add_argument("--name", default=None)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        ap.error("the test split is for final numbers: pass --final")
    if args.sweep and args.split == "test":
        ap.error("--sweep tunes the threshold: dev only")
    random.seed(args.seed)

    qs = load_questions(ROOT / args.questions, args.split)
    chunks = load_chunks()
    if args.smoke:
        gold = {g for q in qs for g in q["gold"]}
        chunks = [c for c in chunks if c["id"] in gold] + random.sample([c for c in chunks if c["id"] not in gold], args.smoke)
    retriever = Retriever(chunks, model_name=args.model, cache_dir=args.cache_dir)
    contexts = {q["id"]: retriever.retrieve(q["question"]) for q in qs}

    judge = LLM() if args.judge else None  # shortcut: generator class doubles as judge until a provider is chosen
    section_text = {}
    for c in chunks:
        section_text[c["id"]] = (section_text[c["id"]] + "\n" if c["id"] in section_text else "") + _body(c)

    if args.backend == "llm":
        backend, extra = LLM(), {}
    elif args.sweep:
        sweep = {}
        for t in [float(x) for x in args.sweep.split(",")]:
            sweep[t] = aggregate_generation(run(Extractive(threshold=t), qs, contexts)[0])
            o = sweep[t]["overall"]
            print(f"threshold {t:.2f}: correct_refusal {o.get('correct_refusal')}  false_refusal {o.get('false_refusal')}"
                  f"  cite_precision {o.get('cite_precision')}  cite_recall {o.get('cite_recall')}")
        args.threshold = max(sweep, key=lambda t: (balanced(sweep[t]), -t))
        print(f"chosen threshold: {args.threshold}")
        backend, extra = Extractive(threshold=args.threshold), {"sweep": {str(t): m["overall"] for t, m in sweep.items()}}
    else:
        backend, extra = Extractive(threshold=args.threshold), {}

    rows, answers = run(backend, qs, contexts, judge=judge, section_text=section_text)
    metrics = aggregate_generation(rows)
    for g, m in metrics.items():
        print(f"{g:<14}" + "  ".join(f"{k}={v}" for k, v in m.items() if not k.endswith("_n")))
    if args.smoke:
        print("smoke run (tiny corpus): nothing written")
        return
    name = args.name or (f"gen_extractive_t{args.threshold}" if args.backend == "extractive" else "gen_llm")
    out = ROOT / "results" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / f"metrics_{args.split}.json").write_text(json.dumps(
        {"config": vars(args), "context_words_budget": retriever.max_context_words, **extra, "metrics": metrics},
        indent=2), encoding="utf8")
    with open(out / f"answers_{args.split}.jsonl", "w", encoding="utf8", newline="\n") as f:
        f.writelines(json.dumps(a, ensure_ascii=False) + "\n" for a in answers)


if __name__ == "__main__":
    main()
