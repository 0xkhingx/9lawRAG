"""Retrievers over data/processed/sections.jsonl. Each ranks section ids (pieces merged by best score)."""
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOKEN = re.compile(r"[a-z0-9]+")
# English function words. First-person ones matter: without them "my"/"me" questions match the oath schedules.
STOPWORDS = frozenset("""a an and are as at be been but by can could did do does for from had has have he her
him his how i if in into is it its may me might my no not of on or our shall she should so than that the their
them then there these they this those to up us was we were what when where which who whom why will with would
you your""".split())


def load_chunks(path=ROOT / "data/processed/sections.jsonl"):
    return [json.loads(l) for l in open(path, encoding="utf8")]


def tokenize(text, stopwords=frozenset()):
    return [t for t in TOKEN.findall(text.lower()) if t not in stopwords]


def doc_text(chunk):
    # Whole sections carry no heading in `text`; pieces already start with one.
    return chunk["text"] if chunk["piece"] else f"{chunk['section_title'] or ''}\n{chunk['text']}"


class BM25:
    """Okapi BM25 (Robertson/Sparck Jones idf with +1, so it never goes negative)."""

    def __init__(self, chunks, k1=1.5, b=0.75, stopwords=frozenset()):
        self.stop = stopwords
        self.ids = [c["id"] for c in chunks]
        self.tfs = [Counter(tokenize(doc_text(c), stopwords)) for c in chunks]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avgdl = sum(self.lens) / len(self.lens)
        df = Counter(t for tf in self.tfs for t in tf)
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.k1, self.b = k1, b

    def search(self, query, k=10):
        """Top-k (section_id, score), best piece per section."""
        q = [t for t in tokenize(query, self.stop) if t in self.idf]
        best = {}
        for i, tf in enumerate(self.tfs):
            s = 0.0
            for t in q:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avgdl))
            if s > best.get(self.ids[i], 0.0):
                best[self.ids[i]] = s
        return sorted(best.items(), key=lambda x: -x[1])[:k]


def device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


# (query prefix, passage prefix) each model family was trained with
PREFIXES = {"bge": ("Represent this sentence for searching relevant passages: ", ""), "e5": ("query: ", "passage: ")}


def prefixes(model_name):
    name = model_name.lower()
    return next((v for k, v in PREFIXES.items() if k in name), ("", ""))


class Dense:
    """Bi-encoder retrieval. Chunk embeddings are cached as .npy (git-ignored; on Colab point cache_dir at Drive)."""

    def __init__(self, chunks, model_name="BAAI/bge-small-en-v1.5", cache_dir=ROOT / "embeddings", batch_size=32):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self.ids = [c["id"] for c in chunks]
        self.device = device()
        self.model = SentenceTransformer(model_name, device=self.device)
        self.query_prefix, passage_prefix = prefixes(model_name)
        texts = [passage_prefix + doc_text(c) for c in chunks]
        lengths = [len(x) for x in self.model.tokenizer(texts)["input_ids"]]
        self.n_truncated = sum(n > self.model.max_seq_length for n in lengths)
        key = hashlib.sha256("\0".join(texts).encode()).hexdigest()[:12]  # new corpus or prefix -> new cache file
        path = Path(cache_dir) / f"{model_name.replace('/', '__')}-{key}.npy"
        if path.exists():
            self.emb = np.load(path)
        else:
            self.emb = self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                         convert_to_numpy=True, show_progress_bar=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self.emb)

    def piece_scores(self, query):
        """Cosine of the query against every chunk, in corpus order."""
        q = self.model.encode([self.query_prefix + query], normalize_embeddings=True, convert_to_numpy=True)[0]
        return (self.emb @ q).tolist()

    def search(self, query, k=10, scores=None):
        """Top-k (section_id, cosine), best piece per section. Pass `scores` to reuse piece_scores()."""
        best = {}
        for sid, s in zip(self.ids, scores if scores is not None else self.piece_scores(query)):
            if s > best.get(sid, -2.0):
                best[sid] = s
        return sorted(best.items(), key=lambda x: -x[1])[:k]


def rrf(rankings, k=10, c=60):
    """Reciprocal rank fusion of ranked id lists (Cormack et al. 2009): score = sum 1/(c + rank)."""
    fused = Counter()
    for ranking in rankings:
        for rank, sid in enumerate(ranking, 1):
            fused[sid] += 1 / (c + rank)
    return [sid for sid, _ in sorted(fused.items(), key=lambda x: (-x[1], x[0]))[:k]]


def cross_ref_map(chunks):
    """section id -> its cross_refs (union over pieces). Refs into other acts come first: for a CAMA section
    that is the BFA amendment, which changes what the section says; then same-act refs in cited order."""
    refs = {}
    for c in chunks:
        seen = refs.setdefault(c["id"], [])
        seen += [r for r in c["cross_refs"] if r not in seen and r != c["id"]]
    act = lambda sid: sid.split(":")[0]
    return {sid: sorted(rs, key=lambda r: act(r) == act(sid)) for sid, rs in refs.items()}


def expand(top, refs, per_section=2):
    """top ids followed by up to per_section cross-referenced sections of each (in rank order, no repeats).

    shortcut: takes the first refs in cross_ref_map order, not by relevance to the query; rank them by
    query similarity if the added sections turn out too noisy."""
    out = list(top)
    for sid in top:
        out += [r for r in refs.get(sid, []) if r not in out][:per_section]
    return out


class Reranker:
    """Cross-encoder over (query, chunk text); a section scores as its best piece."""

    def __init__(self, chunks, model_name="BAAI/bge-reranker-base", batch_size=32):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name, device=device())
        self.batch_size = batch_size
        self.pieces = {}
        for c in chunks:
            self.pieces.setdefault(c["id"], []).append(doc_text(c))

    def rerank(self, query, section_ids):
        pairs = [(sid, t) for sid in section_ids for t in self.pieces[sid]]
        scores = self.model.predict([(query, t) for _, t in pairs], batch_size=self.batch_size, show_progress_bar=False)
        best = {}
        for (sid, _), s in zip(pairs, scores.tolist()):
            best[sid] = max(s, best.get(sid, float("-inf")))
        return sorted(section_ids, key=lambda sid: -best[sid])
