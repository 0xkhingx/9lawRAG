import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review", ROOT / "eval/review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


def test_draft_and_final_are_valid():
    ids = review.sections()
    for path in (review.DRAFT, review.FINAL):
        review.validate(review.load_jsonl(path), ids)  # gold ids exist, schema, unanswerable <-> empty gold


def test_ticks_parsed():
    text = "- [x] **q001** · direct\n- [ ] **q002** · plain\n- [X] **q010** · pidgin\n  - [x] **q099** nested"
    assert review.ticked(text) == {"q001", "q010"}


def test_validate_rejects_gold_on_unanswerable():
    row = {"id": "q1", "question": "?", "type": "unanswerable", "gold": ["x"], "split": "dev", "notes": ""}
    with pytest.raises(AssertionError):
        review.validate([row], {"x": []})
