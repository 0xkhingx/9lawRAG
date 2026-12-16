"""Retrieval metrics over the eval set. Unanswerable questions have no gold and are not scored here."""
import csv
import json
from collections import defaultdict
from pathlib import Path


def load_questions(path, split):
    rows = [json.loads(l) for l in open(Path(path), encoding="utf8") if l.strip()]
    return [r for r in rows if r["split"] == split]


def score(gold, ranked, k=5, mrr_cut=10):
    """hit@k: any gold in top k; all@k: every gold in top k; recall@k: share of gold in top k; MRR@cut: first gold."""
    top, g = ranked[:k], set(gold)
    first = next((i for i, sid in enumerate(ranked[:mrr_cut], 1) if sid in g), None)
    return {f"hit@{k}": float(bool(g & set(top))), f"all@{k}": float(g <= set(top)),
            f"recall@{k}": len(g & set(top)) / len(g), f"mrr@{mrr_cut}": 1 / first if first else 0.0}


def aggregate(per_question):
    """Mean of each metric overall and per question type; per_question rows carry 'type' and metric keys."""
    groups = defaultdict(list)
    for r in per_question:
        groups["overall"].append(r)
        groups[r["type"]].append(r)
    keys = [k for k in per_question[0] if "@" in k]
    return {g: {"n": len(rs), **{k: round(sum(r[k] for r in rs) / len(rs), 4) for k in keys}} for g, rs in groups.items()}


def context_score(gold, context, k=5):
    """Metrics over the context handed to the generator (top k plus any expansion), and its size."""
    g, c = set(gold), set(context)
    return {f"ctx_hit@{k}": float(bool(g & c)), f"ctx_all@{k}": float(g <= c),
            f"ctx_recall@{k}": len(g & c) / len(g), f"ctx_size@{k}": float(len(c))}


def evaluate(search, questions, k=5, context=None):
    """search: question text -> ranked section ids (at least 10).
    context (optional): top-k ids -> context ids (e.g. cross-reference expansion), scored separately."""
    rows = []
    for q in questions:
        if q["gold"]:
            ranked = search(q["question"])
            row = {"id": q["id"], "type": q["type"], **score(q["gold"], ranked, k=k)}
            if context:
                ctx = context(ranked[:k])
                row.update(context_score(q["gold"], ctx, k=k), added=" ".join(ctx[k:]))
            rows.append({**row, "gold": " ".join(q["gold"]), "top": " ".join(ranked[:k])})
    return rows


def write_results(out_dir, split, config, rows, n_questions, **extra):
    """results/<name>/metrics_<split>.json and per_question_<split>.csv; returns the aggregated metrics."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = aggregate(rows)
    body = {"config": config, "n_unanswerable_skipped": n_questions - len(rows), **extra, "metrics": metrics}
    (out_dir / f"metrics_{split}.json").write_text(json.dumps(body, indent=2), encoding="utf8")
    with open(out_dir / f"per_question_{split}.csv", "w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return metrics


def print_metrics(metrics):
    for group, m in metrics.items():
        print(f"{group:<14}" + "  ".join(f"{k}={v}" for k, v in m.items()))
