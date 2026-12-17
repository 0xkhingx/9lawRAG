import pytest

from ninelawrag.evaluation import aggregate_generation, generation_score
from ninelawrag.generation import CITE, DISCLAIMER, LLM, REFUSAL, Extractive, answer, build_prompt, parse_answer
from ninelawrag.judge import agreement, claims, faithfulness, parse_verdicts
from ninelawrag.pipeline import Retriever
from ninelawrag.retrieval import load_chunks


def test_citation_pattern_matches_every_corpus_id():
    ids = {c["id"] for c in load_chunks()}
    missed = [i for i in ids if CITE.fullmatch(f"[{i}]") is None]
    assert not missed, missed[:5]


def test_parse_answer_refusals_and_invalid_citations():
    ctx = {"constitution-1999:s35", "constitution-1999:s46"}
    ok = parse_answer("Within a day [constitution-1999:s35]. Apply to the High Court [constitution-1999:s46].", ctx)
    assert not ok["refused"] and ok["citations"] == ["constitution-1999:s35", "constitution-1999:s46"]
    assert parse_answer(REFUSAL, ctx)["refused"]
    bad = parse_answer("Police may hold you for 48 hours [constitution-1999:s36].", ctx)  # not retrieved
    assert bad["refused"] and bad["invalid_citations"] == ["constitution-1999:s36"]
    assert parse_answer("You will be fine.", ctx)["refused"]  # uncited claims never reach the user


CTX = [{"id": "a:s1", "act": "Act A", "section": "1", "title": "Liberty", "text": "(1) Every person " * 30,
        "score": 0.72, "partial": True},
       {"id": "a:s2", "act": "Act A", "section": "2", "title": "Courts", "text": "(1) The High Court", "score": 0.5}]


def test_prompt_and_extractive_baseline():
    p = build_prompt("Who?", CTX)
    assert p.index("[a:s1] Act A, section 1: Liberty (excerpt)") < p.index("[a:s2]") < p.index("Question: Who?")
    out = Extractive(threshold=0.6, max_words=5).generate("q", CTX)
    assert out.endswith("[a:s1]") and '"(1) Every person (1) Every ..."' in out
    assert Extractive(threshold=0.8).generate("q", CTX) == REFUSAL
    with pytest.raises(NotImplementedError):
        LLM().generate("q", CTX)


class FakeDense:
    """Stands in for the bi-encoder: fixed cosine per chunk index."""
    def __init__(self, chunks, scores):
        self.ids, self.scores = [c["id"] for c in chunks], scores

    def piece_scores(self, query):
        return self.scores

    def search(self, query, k=10, scores=None):
        best = {}
        for sid, s in zip(self.ids, self.scores):
            best[sid] = max(s, best.get(sid, -2))
        return sorted(best.items(), key=lambda x: -x[1])[:k]


def chunk(cid, text, piece=None, refs=()):
    return {"id": cid, "act": "Act", "section": cid.split(":s")[1], "section_title": "T" + cid, "piece": piece,
            "text": (f"Act, Section {cid}\n" if piece else "") + text, "cross_refs": list(refs), "source_pages": [1]}


def test_retriever_context_pieces_expansion_and_answer():
    chunks = [chunk("a:s1", "arrest one", "1/4", ["b:s9"]), chunk("a:s1", "arrest two", "2/4"),
              chunk("a:s1", "arrest three", "3/4"), chunk("a:s1", "arrest four", "4/4"),
              chunk("a:s2", "wages"), chunk("b:s9", "amendment of section 1")]
    r = Retriever(chunks, dense=FakeDense(chunks, [0.9, 0.2, 0.8, 0.7, 0.1, 0.3]), k=1, per_section=1, max_pieces=3)
    ctx = r.retrieve("arrest")
    assert [c["id"] for c in ctx] == ["a:s1", "b:s9"] and [c["via"] for c in ctx] == ["retrieved", "cross_ref"]
    assert ctx[0]["text"] == "arrest one\narrest three\narrest four" and ctx[0]["partial"]  # best 3, document order
    res = answer("arrest", r, Extractive(threshold=0.5))
    assert res["citations"] == ["a:s1"] and res["disclaimer"] == DISCLAIMER


def test_generation_metrics():
    ans = {"id": "q1", "type": "plain", "gold": ["a:s1", "a:s2"]}
    una = {"id": "q2", "type": "unanswerable", "gold": []}
    rows = [{"id": "q1", "type": "plain", **generation_score(ans, {"refused": False, "citations": ["a:s1", "x:s9"]})},
            {"id": "q2", "type": "unanswerable", **generation_score(una, {"refused": True, "citations": []})}]
    assert rows[0]["cite_precision"] == 0.5 and rows[0]["cite_recall"] == 0.5 and rows[0]["correct_refusal"] is None
    m = aggregate_generation(rows)["overall"]
    assert m["correct_refusal"] == 1.0 and m["correct_refusal_n"] == 1 and m["false_refusal"] == 0.0
    assert "faithfulness" not in m


class FakeJudge:
    def complete(self, system, user):
        assert "[a:s1]" in user and "1: Detention" in user
        return "1: SUPPORTED\n2: unsupported"


def test_judge_claims_verdicts_and_agreement():
    text = "Detention is limited [a:s1]. A court must be near. It must be within a day [a:s1]. Good luck."
    cl = claims(text)
    assert [c["citations"] for c in cl] == [["a:s1"], ["a:s1"], ["a:s1"], []]  # uncited sentence inherits the next
    assert parse_verdicts("2: SUPPORTED\n1 - unsupported\ngarbage", 3) == [False, True, False]
    score, labelled = faithfulness("q", "Detention is limited [a:s1]. Bail is automatic [a:s1].", {"a:s1": "text"},
                                   FakeJudge())
    assert score == 0.5 and [c["supported"] for c in labelled] == [True, False]
    assert agreement([True, True, False, False], [True, False, False, False]) == {"n": 4, "agreement": 0.75, "kappa": 0.5}
