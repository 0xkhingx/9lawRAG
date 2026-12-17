"""Faithfulness judging: is each claim in an answer supported by the sections it cites?

The judge is an LLM backend (generation.LLM subclass, ideally a different model from the generator). CLAUDE.md
requires a hand-checked sample and the judge-human agreement rate alongside judge scores: see `agreement`.
"""
import re

from .generation import CITE

JUDGE_SYSTEM = """You check answers about Nigerian legislation against the statutory text they cite.

For each numbered claim, decide whether the cited sections, as quoted, fully support it. A claim that adds
anything not stated in the cited text (a number, a condition, an exception, a consequence) is UNSUPPORTED.
Reply with one line per claim, in order, formatted exactly as:
1: SUPPORTED
2: UNSUPPORTED
No other text."""


def claims(answer_text):
    """Sentences of an answer, each with the citations it carries (a sentence without its own citation inherits
    the next cited one, since writers often cite once at the end of a run of sentences)."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?\]])\s+(?=[A-Z(\"])", answer_text) if s.strip()]
    out, pending = [], []
    for s in sents:
        cites = list(dict.fromkeys(CITE.findall(s)))
        pending.append(s)
        if cites:
            out += [{"claim": p, "citations": cites} for p in pending]
            pending = []
    out += [{"claim": p, "citations": []} for p in pending]  # trailing uncited sentences: unsupported by definition
    return out


def judge_prompt(question, claim_list, section_text):
    """section_text: id -> statutory text of every cited section."""
    cited = sorted({c for cl in claim_list for c in cl["citations"]})
    secs = "\n\n".join(f"[{sid}]\n{section_text[sid]}" for sid in cited if sid in section_text)
    lines = "\n".join(f"{i}: {cl['claim']}" for i, cl in enumerate(claim_list, 1))
    return f"Question: {question}\n\nCited sections:\n\n{secs}\n\nClaims:\n{lines}"


def parse_verdicts(raw, n):
    """List of n booleans (True = supported). Missing or malformed lines count as unsupported."""
    got = {int(m.group(1)): m.group(2).upper() == "SUPPORTED"
           for m in re.finditer(r"^\s*(\d+)\s*[:.)-]\s*(SUPPORTED|UNSUPPORTED)\b", raw, re.M | re.I)}
    return [got.get(i, False) for i in range(1, n + 1)]


def faithfulness(question, answer_text, section_text, judge):
    """Share of claims the judge finds supported; uncited claims are unsupported without asking."""
    cl = claims(answer_text)
    if not cl:
        return None, []
    cited = [c for c in cl if c["citations"]]
    verdicts = iter(parse_verdicts(judge.complete(JUDGE_SYSTEM, judge_prompt(question, cited, section_text)),
                                   len(cited)) if cited else [])
    labelled = [{**c, "supported": next(verdicts) if c["citations"] else False} for c in cl]
    return sum(c["supported"] for c in labelled) / len(labelled), labelled


def agreement(human, judge):
    """Raw agreement and Cohen's kappa between two equal-length lists of boolean labels."""
    assert len(human) == len(judge) and human, "need paired labels"
    n = len(human)
    po = sum(h == j for h, j in zip(human, judge)) / n
    ph, pj = sum(human) / n, sum(judge) / n
    pe = ph * pj + (1 - ph) * (1 - pj)
    return {"n": n, "agreement": round(po, 4), "kappa": round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0}
