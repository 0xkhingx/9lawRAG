"""Hand-verification of the eval set.

    python eval/review.py sheet     # eval/questions.draft.jsonl -> eval/review.md (keeps ticks already made)
    python eval/review.py promote   # ticked rows of eval/review.md -> eval/questions.jsonl

Tick "- [x]" in review.md only after reading the gold text against the question (and, for
unanswerable rows, confirming nothing in the corpus answers it). To fix a row, edit the draft
and run `sheet` again.
"""
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAFT, SHEET, FINAL = ROOT / "eval/questions.draft.jsonl", ROOT / "eval/review.md", ROOT / "eval/questions.jsonl"
TYPES = {"direct", "plain", "pidgin", "multi_section", "unanswerable"}
TICK = re.compile(r"^- \[[xX]\] \*\*(q\d+)\*\*", re.M)


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf8") if l.strip()]


def sections():
    by_id = collections.defaultdict(list)
    for c in load_jsonl(ROOT / "data/processed/sections.jsonl"):
        by_id[c["id"]].append(c)
    return by_id


def validate(rows, ids):
    seen = set()
    for r in rows:
        assert set(r) == {"id", "question", "type", "gold", "split", "notes"}, r["id"]
        assert r["id"] not in seen, f"duplicate {r['id']}"
        seen.add(r["id"])
        assert r["type"] in TYPES and r["split"] in {"dev", "test"}, r["id"]
        assert (r["type"] == "unanswerable") == (not r["gold"]), f"{r['id']}: gold must be empty iff unanswerable"
        missing = [g for g in r["gold"] if g not in ids]
        assert not missing, f"{r['id']}: unknown gold {missing}"


def ticked(text):
    return set(TICK.findall(text))


def sheet():
    rows, secs = load_jsonl(DRAFT), sections()
    validate(rows, secs)
    done = ticked(SHEET.read_text(encoding="utf8")) if SHEET.exists() else set()
    out = ["# Eval set review", "",
           "Tick a row only after checking it by hand. Then: `python eval/review.py promote`.", ""]
    for r in rows:
        out.append(f"- [{'x' if r['id'] in done else ' '}] **{r['id']}** · {r['type']} · {r['split']} · {r['question']}")
        if r["notes"]:
            out.append(f"  - notes: {r['notes']}")
        for g in r["gold"]:
            pieces = secs[g]
            body = "\n\n".join(p["text"].split("\n", 1)[1] if p["piece"] else p["text"] for p in pieces)
            out += [f"  <details><summary>{g} — {pieces[0]['section_title']} (pp. {pieces[0]['source_pages']})</summary>",
                    "", "  ```text", *("  " + ln for ln in body.split("\n")), "  ```", "  </details>"]
        out.append("")
    SHEET.write_text("\n".join(out), encoding="utf8", newline="\n")
    print(f"wrote {SHEET.relative_to(ROOT)}: {len(rows)} rows, {len(done & {r['id'] for r in rows})} already ticked")


def promote():
    rows = load_jsonl(DRAFT)
    validate(rows, sections())
    ok = ticked(SHEET.read_text(encoding="utf8"))
    keep = [r for r in rows if r["id"] in ok]
    with open(FINAL, "w", encoding="utf8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in keep)
    c = collections.Counter((r["type"], r["split"]) for r in keep)
    print(f"wrote {FINAL.relative_to(ROOT)}: {len(keep)}/{len(rows)} verified", dict(sorted(c.items())))


if __name__ == "__main__":
    {"sheet": sheet, "promote": promote}[sys.argv[1] if len(sys.argv) > 1 else "sheet"]()
