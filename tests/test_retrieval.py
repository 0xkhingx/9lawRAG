from ninelawrag.evaluation import aggregate, score
from ninelawrag.retrieval import BM25


def chunk(cid, text, piece=None, title="t"):
    return {"id": cid, "text": text, "piece": piece, "section_title": title}


def test_bm25_ranks_matching_section_and_merges_pieces():
    docs = [chunk("a:s1", "right to personal liberty arrest court"),
            chunk("a:s2", "head\nwages paid in legal tender", piece="1/2"),
            chunk("a:s2", "head\nno deduction from wages beyond one third", piece="2/2"),
            chunk("a:s3", "the senate and house of representatives")]
    ranked = BM25(docs).search("deduction from my wages", k=3)
    assert ranked[0][0] == "a:s2"
    assert [sid for sid, _ in ranked].count("a:s2") == 1  # pieces merged
    assert BM25(docs).search("zzz unknown words") == []


def test_score_and_aggregate():
    s = score(["x", "y"], ["a", "x", "b", "c", "d", "y"], k=5)
    assert s == {"hit@5": 1.0, "all@5": 0.0, "recall@5": 0.5, "mrr@10": 0.5}
    assert score(["z"], ["a", "b"], k=5)["mrr@10"] == 0.0
    agg = aggregate([{"type": "plain", **s}, {"type": "direct", **score(["a"], ["a"], k=5)}])
    assert agg["overall"]["n"] == 2 and agg["overall"]["hit@5"] == 1.0 and agg["plain"]["recall@5"] == 0.5


def test_stopwords_stop_first_person_queries_matching_oaths():
    from ninelawrag.retrieval import STOPWORDS
    docs = [chunk("a:sch7", "I do solemnly swear that I will bear true allegiance and my duty to me"),
            chunk("a:s5", "no deduction shall be made from the wages of a worker")]
    q = "can my boss take a deduction from my wages because of me"
    # on dev the oath schedules ranked top-5 on "my"/"me" alone; with stopwords that overlap counts for nothing
    assert "a:sch7" in [sid for sid, _ in BM25(docs).search(q)]
    assert [sid for sid, _ in BM25(docs, stopwords=STOPWORDS).search(q)] == ["a:s5"]


def test_rrf_rewards_agreement_and_is_deterministic():
    from ninelawrag.retrieval import rrf
    # b is 2nd and 1st: beats a (1st and 3rd); ties broken by id
    assert rrf([["a", "b", "c"], ["b", "c", "a"]], k=3) == ["b", "a", "c"]
    assert rrf([["x"], ["y"]], k=2) == ["x", "y"]
    assert rrf([["a", "b"], []], k=1) == ["a"]


def test_model_prefixes():
    from ninelawrag.retrieval import prefixes
    assert prefixes("intfloat/e5-base-v2") == ("query: ", "passage: ")
    assert prefixes("BAAI/bge-small-en-v1.5")[0].startswith("Represent this sentence")
    assert prefixes("sentence-transformers/all-MiniLM-L6-v2") == ("", "")


def test_cross_ref_map_puts_amending_act_first_and_expand_caps():
    from ninelawrag.retrieval import cross_ref_map, expand
    chunks = [{"id": "cama:s283", "cross_refs": ["cama:s279", "cama:s283", "bfa:sch1-p1"]},
              {"id": "cama:s283", "cross_refs": ["cama:s288"]},
              {"id": "cama:s1", "cross_refs": ["cama:s283"]}]
    refs = cross_ref_map(chunks)
    assert refs["cama:s283"] == ["bfa:sch1-p1", "cama:s279", "cama:s288"]  # other act first, no self-ref
    assert expand(["cama:s283", "cama:s1"], refs, per_section=1) == ["cama:s283", "cama:s1", "bfa:sch1-p1"]
    # s1's only ref is already in the context, so nothing more is added


def test_context_score_counts_expanded_gold():
    from ninelawrag.evaluation import context_score, evaluate
    m = context_score(["a", "b"], ["a", "x", "b"], k=2)
    assert m == {"ctx_hit@2": 1.0, "ctx_all@2": 1.0, "ctx_recall@2": 1.0, "ctx_size@2": 3.0}
    rows = evaluate(lambda q: ["a", "x", "y"], [{"id": "q1", "type": "multi_section", "question": "?", "gold": ["a", "b"]}],
                    k=2, context=lambda top: top + ["b"])
    assert rows[0]["all@2"] == 0.0 and rows[0]["ctx_all@2"] == 1.0 and rows[0]["added"] == "b"
