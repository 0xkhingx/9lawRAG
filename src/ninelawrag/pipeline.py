"""Question -> context sections, with the retrieval configuration chosen on dev in Phase 3
(docs/phase3-retrieval.md): hybrid BM25 (stopwords) + bge-base by RRF, top 5, plus up to 2
cross-referenced sections per top section."""
from .retrieval import BM25, STOPWORDS, Dense, cross_ref_map, expand, load_chunks, rrf

MODEL = "BAAI/bge-base-en-v1.5"


class Retriever:
    def __init__(self, chunks=None, model_name=MODEL, k=5, per_section=2, depth=100, rrf_c=60,
                 max_pieces=3, max_context_words=3500, cache_dir=None, dense=None):
        self.chunks = chunks if chunks is not None else load_chunks()
        kw = {"cache_dir": cache_dir} if cache_dir else {}
        self.dense = dense or Dense(self.chunks, model_name, **kw)
        self.bm25 = BM25(self.chunks, stopwords=STOPWORDS)
        self.refs = cross_ref_map(self.chunks)
        self.k, self.per_section, self.depth, self.rrf_c = k, per_section, depth, rrf_c
        self.max_pieces, self.max_context_words = max_pieces, max_context_words
        self.by_section = {}
        for i, c in enumerate(self.chunks):
            self.by_section.setdefault(c["id"], []).append(i)

    def retrieve(self, question):
        """Context sections in rank order: the top k, then their cross-references. Each carries the text of its
        pieces (all of them if the section has <= max_pieces, else the best max_pieces by query similarity, in
        document order) and its best cosine, which the extractive baseline uses as a confidence score."""
        scores = self.dense.piece_scores(question)
        ranked = rrf([[s for s, _ in self.dense.search(question, self.depth, scores=scores)],
                      [s for s, _ in self.bm25.search(question, self.depth)]], k=self.k, c=self.rrf_c)
        ids = expand(ranked, self.refs, per_section=self.per_section)
        out, words = [], 0
        for rank, sid in enumerate(ids):
            idx = self.by_section.get(sid)
            if not idx:
                continue  # cross-ref to a section outside the corpus
            keep = sorted(sorted(idx, key=lambda i: -scores[i])[:self.max_pieces])
            text = "\n".join(_body(self.chunks[i]) for i in keep)
            n = len(text.split())
            if out and words + n > self.max_context_words:
                break  # shortcut: cuts lowest-ranked sections at a word budget; count model tokens once a model is chosen
            first = self.chunks[idx[0]]
            out.append({"id": sid, "act": first["act"], "section": first["section"], "title": first["section_title"],
                        "text": text, "score": max(scores[i] for i in idx),
                        "via": "retrieved" if rank < len(ranked) else "cross_ref",
                        "partial": len(keep) < len(idx), "source_pages": sorted({p for i in keep for p in self.chunks[i]["source_pages"]})})
            words += n
        return out


def _body(chunk):
    """Piece text without the heading line that split pieces repeat."""
    return chunk["text"].split("\n", 1)[1] if chunk["piece"] else chunk["text"]
