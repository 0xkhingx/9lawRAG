"""Retrieval metrics over the eval set. Unanswerable questions have no gold and are not scored here."""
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
