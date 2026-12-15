"""Sample chunks and check their text against the source PDF pages.

Automatic part: word-level match of each chunk's text against its source pages
(coverage = share of chunk words found, in order, in the page text).
Manual part: writes a checklist for the hand spot-check (Phase 1).

    python experiments/spotcheck_chunks.py --n 30 --seed 13
"""
import argparse
import collections
import difflib
import json
import random
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile(r"[a-z0-9]+")


def words(text):
    return WORD.findall(text.lower())


def coverage(chunk_text, page_text):
    a, b = words(chunk_text), words(page_text)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(blk.size for blk in sm.get_matching_blocks())
    missing = [" ".join(a[i1:i2]) for op, i1, i2, _, _ in sm.get_opcodes() if op in ("replace", "delete")]
    return matched / max(len(a), 1), missing


def sample(chunks, n, seed):
    # Stratified by act, proportional with at least 2 per act, so small acts get looked at.
    rng = random.Random(seed)
    by_act = collections.defaultdict(list)
    for c in chunks:
        by_act[c["act_id"]].append(c)
    quota = {a: max(2, round(n * len(cs) / len(chunks))) for a, cs in by_act.items()}
    while sum(quota.values()) > n:
        quota[max(quota, key=quota.get)] -= 1
    return [c for a, cs in sorted(by_act.items()) for c in rng.sample(cs, quota[a])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--out", default="results/spotcheck_chunks")
    args = ap.parse_args()

    chunks = [json.loads(l) for l in open(ROOT / "data/processed/sections.jsonl", encoding="utf8")]
    picked = sample(chunks, args.n, args.seed)
    docs, rows = {}, []
    for c in picked:
        doc = docs.setdefault(c["source_file"], fitz.open(ROOT / c["source_file"]))
        # One page either side: headings prepended to split pieces can sit on an earlier page.
        pages = range(max(min(c["source_pages"]) - 1, 1), min(max(c["source_pages"]) + 1, doc.page_count) + 1)
        cov, missing = coverage(c["text"], "\n".join(doc[p - 1].get_text() for p in pages))
        # Reverse check (truncation): page words on this chunk's pages that no chunk on those pages contains.
        span = set(c["source_pages"])
        neighbours = "\n".join(o["text"] for o in chunks
                               if o["source_file"] == c["source_file"] and span & set(o["source_pages"]))
        page_text = "\n".join(doc[p - 1].get_text() for p in sorted(span))
        rev, uncovered = coverage(page_text, neighbours)
        rows.append({"id": c["id"], "piece": c["piece"], "source_pages": c["source_pages"],
                     "n_words": len(words(c["text"])), "coverage": round(cov, 4),
                     "missing": [m for m in missing if m][:10],
                     "page_coverage": round(rev, 4), "page_uncovered": [u for u in uncovered if u][:15]})

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "auto.json").write_text(json.dumps({"seed": args.seed, "n": len(rows), "rows": rows}, indent=2), encoding="utf8")

    lines = ["# Chunk spot-check", "",
             f"Seed {args.seed}, {len(rows)} chunks. For each: open the PDF at the pages, check the text matches",
             "(headers/footers/page numbers removed only), the boundaries are right (nothing from the next section,",
             "nothing cut off), and chapter/part/title metadata are correct. Mark `[x]` OK or note the problem.", "",
             "| ok | id | pages | chunk in PDF | pages in chunks | note |", "|---|---|---|---|---|---|"]
    lines += [f"| [ ] | `{r['id']}`{' ' + r['piece'] if r['piece'] else ''} | {r['source_pages']} "
              f"| {r['coverage']:.1%} | {r['page_coverage']:.1%} | |" for r in rows]
    (out / "checklist.md").write_text("\n".join(lines) + "\n", encoding="utf8")

    for r in sorted(rows, key=lambda r: r["coverage"]):
        print(f"{r['coverage']:7.1%} {r['page_coverage']:7.1%}  {r['id']:<32} {r['missing'][:2]}  UNCOVERED {r['page_uncovered']}")


if __name__ == "__main__":
    main()
