"""HTTP API over the Q&A pipeline.

    uvicorn api.main:app --reload            # from the repo root

Environment:
    NINELAW_BACKEND    extractive (default; no model needed) or llm (needs generation.LLM.complete implemented)
    NINELAW_THRESHOLD  extractive refusal threshold on top cosine (default 0.6; set to the dev-chosen value)
    NINELAW_CACHE_DIR  where the bge-base chunk embeddings (.npy) live (default ./embeddings)

Every response carries the disclaimer: this is legal information, not legal advice (CLAUDE.md).
"""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ninelawrag.generation import DISCLAIMER, LLM, Extractive, answer  # noqa: E402
from ninelawrag.pipeline import _body  # noqa: E402

REFUSAL_MESSAGE = ("I couldn't find an answer to this in the legislation I cover (the 1999 Constitution, CAMA 2020, "
                   "the Business Facilitation Act 2022, the Electoral Act 2026, the Labour Act and the Nigeria Data "
                   "Protection Act 2023), so I won't guess.")
state = {}


def load():
    from ninelawrag.pipeline import Retriever  # heavy: loads the embedding model
    retriever = Retriever(cache_dir=os.environ.get("NINELAW_CACHE_DIR"))
    backend = LLM() if os.environ.get("NINELAW_BACKEND") == "llm" else \
        Extractive(threshold=float(os.environ.get("NINELAW_THRESHOLD", "0.6")))
    sections = {}
    for c in retriever.chunks:
        s = sections.setdefault(c["id"], {"id": c["id"], "act": c["act"], "section": c["section"],
                                          "title": c["section_title"], "chapter": c["chapter"], "part": c["part"],
                                          "text": "", "source_file": c["source_file"], "source_pages": []})
        s["text"] = (s["text"] + "\n" if s["text"] else "") + _body(c)
        s["source_pages"] = sorted(set(s["source_pages"]) | set(c["source_pages"]))
    return {"retriever": retriever, "backend": backend, "sections": sections}


@asynccontextmanager
async def lifespan(app):
    if not state:  # tests inject their own state
        state.update(load())
    yield


app = FastAPI(title="9lawRAG", description="Questions answered from Nigerian legislation, with citations. "
                                           "Legal information, not legal advice.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("NINELAW_CORS", "http://localhost:3000").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


def get_state():
    return state


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)

    @field_validator("question")
    @classmethod
    def strip(cls, v):
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("question is empty")
        return v


class Section(BaseModel):
    id: str
    act: str
    section: str
    title: str | None
    text: str
    source_pages: list[int]
    via: str | None = None  # retrieved | cross_ref (only in /ask results)
    partial: bool = False


class Answer(BaseModel):
    question: str
    refused: bool
    answer: str
    citations: list[str]
    sections: list[Section]  # the cited sections when answered; the retrieved context when refused
    disclaimer: str


@app.get("/health")
def health(s=Depends(get_state)):
    return {"status": "ok", "backend": type(s["backend"]).__name__, "sections": len(s["sections"])}


@app.post("/ask", response_model=Answer)
def ask(body: Ask, s=Depends(get_state)):
    try:
        res = answer(body.question, s["retriever"], s["backend"])
    except NotImplementedError as e:  # llm backend selected but not wired up
        raise HTTPException(503, str(e))
    shown = [c for c in res["contexts"] if c["id"] in res["citations"]] if not res["refused"] else res["contexts"]
    return Answer(question=res["question"], refused=res["refused"],
                  answer=REFUSAL_MESSAGE if res["refused"] else res["answer"], citations=res["citations"],
                  sections=[Section(**c) for c in shown], disclaimer=DISCLAIMER)


@app.get("/sections/{section_id}")
def section(section_id: str, s=Depends(get_state)):
    sec = s["sections"].get(section_id)
    if not sec:
        raise HTTPException(404, f"unknown section id {section_id!r}")
    return {**sec, "disclaimer": DISCLAIMER}
