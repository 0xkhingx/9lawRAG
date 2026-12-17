"""Answer generation over retrieved sections.

A backend is anything with `generate(question, contexts) -> str`. The LLM backend is not wired up yet
(no API budget): `LLM` builds the prompt and parses the reply, and only `complete()` is missing.
`Extractive` needs no model: it quotes the top section, or refuses when retrieval confidence is low.
"""
import re

DISCLAIMER = ("This is legal information drawn from the text of Nigerian legislation, not legal advice. "
              "For advice on your situation, consult a qualified legal practitioner.")
REFUSAL = "INSUFFICIENT_CONTEXT"
CITE = re.compile(r"\[([a-z0-9-]+:(?:s\d+[A-Z]*(?:\(\w+\))*|sch\d+(?:-p\d+)?|preamble))\]")

SYSTEM_PROMPT = f"""You answer questions about Nigerian legislation using only the numbered sections provided.

Rules:
1. Use only the provided sections. Do not use outside knowledge, and do not guess.
2. End every sentence that states what the law says with the id of the section that supports it, in square
   brackets, exactly as given, for example [constitution-1999:s35]. Cite only ids that appear in the sections.
3. If the sections do not answer the question, reply with exactly {REFUSAL} and nothing else.
4. State what the law says; do not advise the person what to do. Answer in plain English, even if the question
   is in Nigerian Pidgin.
5. Be brief: two to five sentences."""


def build_prompt(question, contexts):
    """User message: the context sections, then the question."""
    blocks = [f"[{c['id']}] {c['act']}, section {c['section']}: {c['title']}"
              + (" (excerpt)" if c.get("partial") else "") + f"\n{c['text']}" for c in contexts]
    return "Sections:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def parse_answer(raw, context_ids):
    """Split a reply into answer text, citations (in order, no repeats) and citations not in the context.
    CLAUDE.md: answers may only cite retrieved sections, so any invalid citation turns the answer into a refusal."""
    text = raw.strip()
    if not text or text.startswith(REFUSAL):
        return {"refused": True, "answer": "", "citations": [], "invalid_citations": []}
    cites = list(dict.fromkeys(CITE.findall(text)))
    invalid = [c for c in cites if c not in context_ids]
    if invalid or not cites:  # uncited or citing unseen sections: not allowed to reach the user
        return {"refused": True, "answer": "", "citations": cites, "invalid_citations": invalid, "rejected": text}
    return {"refused": False, "answer": text, "citations": cites, "invalid_citations": []}


class LLM:
    """Chat-model backend. Subclass and implement complete(system, user) -> reply text (any provider or a local
    model); prompt building and parsing are already done here."""

    def complete(self, system, user):
        raise NotImplementedError("No LLM backend configured yet: implement LLM.complete() for a provider")

    def generate(self, question, contexts):
        return self.complete(SYSTEM_PROMPT, build_prompt(question, contexts))


class Extractive:
    """Model-free baseline: quote the first sentences of the top section with its citation; refuse when the top
    section's best cosine is under `threshold` (chosen on dev)."""

    def __init__(self, threshold=0.6, max_words=80):
        self.threshold, self.max_words = threshold, max_words

    def generate(self, question, contexts):
        if not contexts or contexts[0]["score"] < self.threshold:
            return REFUSAL
        top = contexts[0]
        words = top["text"].split()
        quote = " ".join(words[:self.max_words]) + (" ..." if len(words) > self.max_words else "")
        return f"{top['act']}, section {top['section']} ({top['title']}) provides: \"{quote}\" [{top['id']}]"


def answer(question, retriever, backend):
    """Full pipeline result, as the API will return it (disclaimer always attached)."""
    contexts = retriever.retrieve(question)
    parsed = parse_answer(backend.generate(question, contexts), {c["id"] for c in contexts})
    return {"question": question, **parsed, "contexts": contexts, "disclaimer": DISCLAIMER}
