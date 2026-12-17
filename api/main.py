"""HTTP API over the Q&A pipeline.

    uvicorn api.main:app --reload            # from the repo root

Environment:
    NINELAW_BACKEND    extractive (default; no model needed) or llm (needs generation.LLM.complete implemented)
    NINELAW_THRESHOLD  extractive refusal threshold on top cosine (default 0.6; set to the dev-chosen value)
    NINELAW_CACHE_DIR  where the chunk embeddings (.npy) live (default ./embeddings)
    NINELAW_MODEL      embedding model (default the Phase 3 choice, BAAI/bge-base-en-v1.5; bge-small is lighter on CPU)
    NINELAW_CORS       comma-separated origins allowed to call the API (default http://localhost:3000)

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
# Version of each act in the corpus (data/SOURCES.md), shown beside every section
VERSIONS = {
    "constitution-1999": "Consolidated text with the First to Fifth Alterations (to 2023)",
    "cama-2020": "Act No. 3 of 2020 as enacted; amended by the Business Facilitation Act 2022",
    "bfa-2022": "Act No. 5 of 2022, in force 8 February 2023",
    "electoral-act-2026": "Act No. 1 of 2026 (replaced the Electoral Act 2022)",
    "labour-act": "Revised edition in the Laws of the Federation of Nigeria 2004",
    "ndpa-2023": "Act No. 37 of 2023",
}
AMENDING_ACTS = ("bfa-2022",)
state = {}


def load():
    from ninelawrag.pipeline import Retriever  # heavy: loads the embedding model
    from ninelawrag.pipeline import MODEL
    retriever = Retriever(model_name=os.environ.get("NINELAW_MODEL", MODEL), cache_dir=os.environ.get("NINELAW_CACHE_DIR"))
    backend = LLM() if os.environ.get("NINELAW_BACKEND") == "llm" else \
        Extractive(threshold=float(os.environ.get("NINELAW_THRESHOLD", "0.6")))
    return {"retriever": retriever, "backend": backend, "sections": build_sections(retriever.chunks)}


def build_sections(chunks):
    """section id -> full section (pieces joined) with breadcrumb, version and amending provisions."""
    sections = {}
    for c in chunks:
        s = sections.setdefault(c["id"], {"id": c["id"], "act_id": c["act_id"], "act": c["act"],
                                          "section": c["section"], "title": c["section_title"],
                                          "chapter": c["chapter"], "chapter_title": c["chapter_title"],
                                          "part": c["part"], "version": VERSIONS.get(c["act_id"], ""),
                                          "amended_by": [], "text": "", "source_file": c["source_file"],
                                          "source_pages": []})
        s["text"] = (s["text"] + "\n" if s["text"] else "") + _body(c)
        s["source_pages"] = sorted(set(s["source_pages"]) | set(c["source_pages"]))
        s["amended_by"] += [r for r in c["cross_refs"] if r.startswith(AMENDING_ACTS) and r not in s["amended_by"]
                            and not c["act_id"].startswith(AMENDING_ACTS)]
    return sections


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
    act_id: str = ""
    act: str
    section: str
    title: str | None
    chapter: str | None = None
    chapter_title: str | None = None
    part: str | None = None
    version: str = ""
    amended_by: list[str] = []
    text: str  # in /ask results, the excerpt the answer was drawn from (see partial)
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
                  sections=[Section(**{**s["sections"].get(c["id"], {}), **c}) for c in shown],
                  disclaimer=DISCLAIMER)


@app.get("/sections/{section_id}")
def section(section_id: str, s=Depends(get_state)):
    sec = s["sections"].get(section_id)
    if not sec:
        raise HTTPException(404, f"unknown section id {section_id!r}")
    return {**sec, "disclaimer": DISCLAIMER}
