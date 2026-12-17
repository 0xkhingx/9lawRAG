import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ninelawrag.generation import DISCLAIMER, Extractive

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("api_main", ROOT / "api/main.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

CTX = [{"id": "constitution-1999:s35", "act": "Constitution", "section": "35", "title": "Right to personal liberty",
        "text": "(4) ... within a reasonable time", "score": 0.8, "via": "retrieved", "partial": False,
        "source_pages": [49, 50]},
       {"id": "constitution-1999:s46", "act": "Constitution", "section": "46", "title": "Special jurisdiction",
        "text": "(1) Any person ...", "score": 0.6, "via": "retrieved", "partial": False, "source_pages": [53]}]


class FakeRetriever:
    def __init__(self, ctx):
        self.ctx = ctx

    def retrieve(self, q):
        return self.ctx


@pytest.fixture
def client():
    api.state.clear()
    api.state.update({"retriever": FakeRetriever(CTX), "backend": Extractive(threshold=0.7),
                      "sections": {"constitution-1999:s35": {"id": "constitution-1999:s35", "text": "full text"}}})
    with TestClient(api.app) as c:
        yield c
    api.state.clear()


def test_ask_answers_with_cited_sections_and_disclaimer(client):
    r = client.post("/ask", json={"question": "  How long can police   hold me? "})
    assert r.status_code == 200
    body = r.json()
    assert body["question"] == "How long can police hold me?" and not body["refused"]
    assert body["citations"] == ["constitution-1999:s35"] and [s["id"] for s in body["sections"]] == body["citations"]
    assert body["disclaimer"] == DISCLAIMER


def test_ask_refusal_still_carries_disclaimer(client):
    api.state["backend"] = Extractive(threshold=0.95)
    body = client.post("/ask", json={"question": "What is the VAT rate?"}).json()
    assert body["refused"] and body["answer"] == api.REFUSAL_MESSAGE and body["citations"] == []
    assert body["disclaimer"] == DISCLAIMER


@pytest.mark.parametrize("q", ["", "  ", "x" * 501])
def test_ask_rejects_bad_input(client, q):
    assert client.post("/ask", json={"question": q}).status_code == 422


def test_sections_and_llm_not_configured(client):
    assert client.get("/sections/constitution-1999:s35").json()["disclaimer"] == DISCLAIMER
    assert client.get("/sections/nope:s1").status_code == 404
    api.state["backend"] = api.LLM()
    assert client.post("/ask", json={"question": "anything at all"}).status_code == 503
    assert client.get("/health").json()["backend"] == "LLM"


def test_build_sections_on_real_corpus():
    from ninelawrag.retrieval import load_chunks
    secs = api.build_sections(load_chunks())
    s127 = secs["cama-2020:s127"]
    assert s127["amended_by"] == ["bfa-2022:sch1-p1"] and s127["version"].startswith("Act No. 3 of 2020")
    s35 = secs["constitution-1999:s35"]
    assert (s35["chapter"], s35["chapter_title"]) == ("IV", "Fundamental Rights") and s35["amended_by"] == []
    assert "(4) Any person who is arrested" in s35["text"] and "Section 35:" not in s35["text"]  # pieces, no headings
    assert secs["bfa-2022:sch1-p1"]["amended_by"] == []  # the amending act itself is not "amended by" itself
