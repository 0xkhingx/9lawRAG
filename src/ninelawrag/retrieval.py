"""Retrievers over data/processed/sections.jsonl. Each ranks section ids (pieces merged by best score)."""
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
