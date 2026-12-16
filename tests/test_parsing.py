import re
from functools import lru_cache

import pytest

from ninelawrag import parsing
from ninelawrag.parsing import ROOT, _cross_refs, _join, _split

PDF = ROOT / parsing.CONSTITUTION["source_file"]
needs_pdf = pytest.mark.skipif(not PDF.exists(), reason="Constitution PDF not downloaded (see data/SOURCES.md)")


@lru_cache
def chunks():
    return parsing.parse_constitution()


def by_section(num):
    return [c for c in chunks() if c["section"] == num]


# --- pure helpers -------------------------------------------------------------

def test_join_keeps_subsections_and_removes_soft_hyphen():
    assert _join(["(1) A person shall", "not be estab­", "lished.", "(a) first"]) == \
        "(1) A person shall not be established.\n(a) first"


def test_join_keeps_real_hyphen():
    assert _join(["promotion of inter-", "African solidarity"]) == "promotion of inter-African solidarity"


def test_cross_refs_skip_other_acts():
    text = "subject to sections 33 and 35 of this Constitution and section 4 of the Evidence Act"
    assert _cross_refs(text, "45", None, "x") == ["33", "35"]


def test_split_never_cuts_inside_subsection():
    text = "\n".join(f"({i}) " + "word " * 100 for i in range(1, 6))
    pieces = _split(text)
    assert len(pieces) > 1
    assert all(p.startswith("(") for p in pieces)


# --- the real Constitution ------------------------------------------------------

@needs_pdf
def test_all_sections_present_once():
    firsts = [c["section"] for c in chunks()
              if re.fullmatch(r"\d+[A-Z]*", c["section"]) and (c["piece"] is None or c["piece"].startswith("1/"))]
    assert len(firsts) == len(set(firsts))
    assert {int(re.match(r"\d+", s).group()) for s in firsts} == set(range(1, 321))
    assert {"16A", "225A", "254A", "254F"} <= set(firsts)  # inserted by alterations


@needs_pdf
def test_section_1():
    (s1,) = by_section("1")
    assert (s1["chapter"], s1["chapter_title"], s1["part"]) == ("I", "General Provisions", "I")
    assert s1["section_title"] == "Supremacy of the Constitution"
    assert s1["text"].startswith("(1) This Constitution is supreme")
    assert s1["source_pages"] == [23, 24]


@needs_pdf
def test_inserted_section_16A_heavy_font():
    (s,) = by_section("16A")
    assert s["section_title"] == "Food security" and s["chapter"] == "II"


@needs_pdf
def test_wrapped_and_hyphenated_title():
    assert by_section("285")[0]["section_title"].startswith(
        "Time for determination of pre-election matters, establishment of Election Tribunals")


@needs_pdf
def test_title_on_separate_line():
    assert by_section("316")[0]["section_title"] == "Existing offices, courts and authorities"


@needs_pdf
def test_editorial_notes_not_in_text():
    for c in chunks():
        assert "Alteration)" not in c["text"], c["id"]
        assert not re.search(r"\[[^\]]*Schedule\]", c["text"]), c["id"]


@needs_pdf
def test_long_sections_split_with_heading():
    pieces = by_section("35")
    assert len(pieces) > 1 and pieces[0]["piece"] == f"1/{len(pieces)}"
    assert all("Section 35: Right to personal liberty" in p["text"].split("\n")[0] for p in pieces)
    assert max(len(c["text"].split()) for c in chunks()) <= parsing.MAX_WORDS + 40


@needs_pdf
def test_cross_refs():
    assert {"constitution-1999:s33", "constitution-1999:s35", "constitution-1999:s305"} <= set(
        by_section("45")[0]["cross_refs"])


@needs_pdf
def test_schedules_and_preamble_present():
    ids = {c["id"].split(":")[1] for c in chunks()}
    assert {"preamble", "sch1-p1", "sch1-p2", "sch2-p1", "sch2-p2", "sch2-p3", "sch3-p1", "sch3-p2",
            "sch3-p3", "sch4", "sch5-p1", "sch5-p2", "sch6", "sch7"} <= ids
    excl = [c for c in chunks() if c["id"].endswith(":sch2-p1")]
    assert excl[0]["section_title"] == "Exclusive Legislative List"
    assert "34. Labour, including trade unions" in "\n".join(c["text"] for c in excl)


@needs_pdf
def test_state_table_rows():
    rows = [l for c in chunks() if c["id"].endswith(":sch1-p1") for l in c["text"].split("\n") if " | " in l]
    assert len(rows) == 37  # header + 36 states
    assert rows[2].startswith("Adamawa | Demsa, Fufore") and rows[2].endswith("| Yola")  # cell shared a text line
    assert rows[3].startswith("Akwa Ibom | Abak")  # state name wrapped over two lines


@needs_pdf
def test_schedule_cross_refs():
    s4 = by_section("4")[0]["cross_refs"]
    assert "constitution-1999:sch2-p1" in s4 and "constitution-1999:sch2-p2" in s4


# --- Nigeria Data Protection Act 2023 (gazette layout) ---------------------------

NDPA_PDF = ROOT / parsing.NDPA["source_file"]


@lru_cache
def ndpa():
    return parsing.parse_gazette(parsing.NDPA)


def ndpa_section(num):
    return [c for c in ndpa() if c["section"] == num]


@pytest.mark.skipif(not NDPA_PDF.exists(), reason="NDPA PDF not downloaded")
def test_ndpa_sections_titles_parts():
    firsts = [c for c in ndpa() if c["piece"] is None or c["piece"].startswith("1/")]
    nums = [c["section"] for c in firsts if c["section"] != "sch1"]
    assert nums == [str(i) for i in range(1, 67)]
    assert all(c["section_title"] for c in firsts)
    s1 = ndpa_section("1")[0]
    assert (s1["section_title"], s1["part"]) == ("Objectives", "I")
    assert s1["text"].startswith("(1) The objectives of this Act are to")
    assert ndpa_section("18")[0]["section_title"] == "Pension"  # statute citation in margin not appended
    assert ndpa_section("39")[0]["section_title"]  # no margin note in gazette: falls back to arrangement
    assert ndpa_section("57")[0]["section_title"].endswith("employees of the Commission")


@pytest.mark.skipif(not NDPA_PDF.exists(), reason="NDPA PDF not downloaded")
def test_ndpa_schedule_and_refs():
    sch = ndpa_section("sch1")
    assert "ndpa-2023:s8" in sch[0]["cross_refs"]
    assert "\n1. Subject to the provisions of this Act, the Council may make standing orders" in sch[0]["text"]
    assert {"ndpa-2023:s24", "ndpa-2023:s25"} <= set(ndpa_section("3")[0]["cross_refs"])
    assert not any("I, certify" in c["text"] or "EXPLANATORY" in c["text"] for c in ndpa())


# --- Electoral Act 2026 (gazette layout, three schedules) -------------------------

ELECTORAL_PDF = ROOT / parsing.ELECTORAL["source_file"]


@lru_cache
def electoral():
    return parsing.parse_gazette(parsing.ELECTORAL)


def electoral_section(num):
    return [c for c in electoral() if c["section"] == num]


@pytest.mark.skipif(not ELECTORAL_PDF.exists(), reason="Electoral Act PDF not downloaded")
def test_electoral_sections_and_titles():
    firsts = [c for c in electoral() if c["piece"] is None or c["piece"].startswith("1/")]
    assert [c["section"] for c in firsts if not c["section"].startswith("sch")] == [str(i) for i in range(1, 157)]
    assert all(c["section_title"] for c in firsts)
    assert electoral_section("74")[0]["text"].startswith("(1) The Resident Electoral Commissioner")  # number not bold
    assert electoral_section("150")[0]["section_title"] == "Delegation of powers of the Commission"  # "1" + bold "50."
    assert electoral_section("110")[0]["section_title"] == "Election of Area Council Chairman"  # 10pt margin note
    assert all("Election of Area" not in c["text"].split("\n", 1)[1] for c in electoral_section("110"))  # body, not heading
    assert electoral_section("120")[0]["section_title"] == "Disorderly behavior at political meetings"
    assert electoral_section("143")[0]["section_title"] == "Rules of procedure for election petition"  # citation dropped
    assert electoral_section("103")[0]["section_title"].startswith("Election to offices of Chairman, Vice-Chairman")


@pytest.mark.skipif(not ELECTORAL_PDF.exists(), reason="Electoral Act PDF not downloaded")
def test_electoral_schedules():
    ids = {c["id"] for c in electoral()}
    assert {"electoral-act-2026:sch1", "electoral-act-2026:sch2", "electoral-act-2026:sch3"} <= ids
    assert len([c for c in electoral() if c["id"].endswith(":sch1")]) > 1  # forms TF 001-008 stay in sch1
    assert "electoral-act-2026:s143" in electoral_section("sch1")[0]["cross_refs"]
    assert electoral_section("sch3")[0]["text"].split("\n")[1:3] == ["SECTION A", "FORM EC. 1"]
    assert not any("I certify" in c["text"] or "EXPLANATORY" in c["text"] for c in electoral())


# --- Labour Act (LFN 2004 scan, OCR text layer) -----------------------------------

LABOUR_PDF = ROOT / parsing.LABOUR["source_file"]


@lru_cache
def labour():
    return parsing.parse_lfn(parsing.LABOUR)


def labour_section(num):
    return [c for c in labour() if c["section"] == num]


@pytest.mark.skipif(not LABOUR_PDF.exists(), reason="Labour Act PDF not downloaded")
def test_labour_sections_parts_and_end():
    firsts = [c for c in labour() if c["piece"] is None or c["piece"].startswith("1/")]
    assert [c["section"] for c in firsts] == [str(i) for i in range(1, 93)] + ["sch1"]  # "1 6.", "4 7 _", "87," OCR
    assert all(c["section_title"] for c in firsts)
    assert {c["part"] for c in firsts if c["section"] in ("49", "73")} == {"III"}  # "PART Ill"
    assert labour_section("75")[0]["part"] == "IV"
    assert not any("SUBSIDIARY" in c["text"] or "Regulation" in c["section_title"] and c["section"] == "sch1"
                   for c in labour())  # Labour Regulations and Dock Labour Rules are not the Act


@pytest.mark.skipif(not LABOUR_PDF.exists(), reason="Labour Act PDF not downloaded")
def test_labour_text_layout():
    s1 = labour_section("1")[0]["text"].split("\n")
    # "(a)" label sits 0.5pt below its text in the OCR; wrapped "pay-/able" rejoined
    assert s1[1] == "(a) the wages of a worker shall in all contracts be made payable in legal tender and not otherwise; and"
    assert "\nProvided that, with the prior consent in writing" in labour_section("5")[0]["text"]
    assert "[1989 No. 25.]" not in labour_section("5")[0]["text"] + labour_section("5")[-1]["text"]
    assert "Protection of wages" not in (labour_section("1")[0]["text"])  # group heading is not text


@pytest.mark.skipif(not LABOUR_PDF.exists(), reason="Labour Act PDF not downloaded")
def test_labour_ocr_fixes():
    text = "\n".join(c["text"] + " " + c["section_title"] for c in labour())
    for junk in ["tbe ", "!b", "Ibis", "~", "�", "NSOO", "Nl,OOO", "(I)"]:
        assert junk not in text, junk
    assert "fine not exceeding N500 or to imprisonment" in labour_section("53")[0]["text"]  # printed "#500"
    assert "(f) his Nigerian Social Insurance Trust Fund number" in labour_section("75")[0]["text"]
    assert labour_section("56")[0]["section_title"] == "Underground work"


@pytest.mark.skipif(not LABOUR_PDF.exists(), reason="Labour Act PDF not downloaded")
def test_labour_schedule_and_refs():
    sch = labour_section("sch1")[0]
    assert sch["section_title"] == "Transitional and saving provisions"
    assert "labour-act:s90" in sch["cross_refs"]
    assert "labour-act:s65" not in sch["cross_refs"]  # "sections 65 and 70 respectively of the repealed Act"
    assert sch["text"].endswith("repealed by section 90 (1) of this Act.")


# --- Business Facilitation Act 2022 (gazette; Schedule Parts amend other Acts) ------

BFA_PDF = ROOT / parsing.BFA["source_file"]


@lru_cache
def bfa():
    return parsing.parse_gazette(parsing.BFA)


def bfa_section(num):
    return [c for c in bfa() if c["section"] == num]


@pytest.mark.skipif(not BFA_PDF.exists(), reason="BFA PDF not downloaded")
def test_bfa_sections_and_schedule_parts():
    firsts = [c for c in bfa() if c["piece"] is None or c["piece"].startswith("1/")]
    assert [c["section"] for c in firsts] == [str(i) for i in range(1, 12)] + [f"sch1-p{i}" for i in range(1, 22)]
    assert all(c["section_title"] for c in firsts)
    p1 = bfa_section("sch1-p1")
    assert p1[0]["section_title"] == "COMPANIES AND ALLIED MATTERS ACT" and p1[0]["part"] == "I"
    assert "Section 78 of the Principal Act is amended in subsection (3)" in p1[0]["text"]
    assert bfa_section("sch1-p12")[0]["section_title"].endswith("ACQUISITION AND PROMOTION ACT")  # small 2nd line
    assert "Part None" not in bfa_section("7")[0]["text"]  # the Act has no Parts
    assert not any("EXPLANATORY" in c["text"] or "I, certify" in c["text"] for c in bfa())


@pytest.mark.skipif(not BFA_PDF.exists(), reason="BFA PDF not downloaded")
def test_bfa_cross_refs():
    assert len(bfa_section("9")[0]["cross_refs"]) == 21  # "the Schedule to this Act" -> every Part
    # "section 6" inside an amendment means the amended Act's section 6, not the BFA's
    assert all(c["cross_refs"] == [] for c in bfa() if c["section"].startswith("sch") and c["section"] != "sch1-p1")
    # Part I amends CAMA (in the corpus): each piece links the CAMA sections it amends
    p1 = bfa_section("sch1-p1")
    assert p1[0]["cross_refs"][0] == "cama-2020:s78" and "cama-2020:s868" in p1[-1]["cross_refs"]
    assert sorted(r for c in p1 for r in c["cross_refs"]) == sorted({r for c in p1 for r in c["cross_refs"]})  # no repeats
    assert len({r for c in p1 for r in c["cross_refs"]}) == 20


# --- CAMA 2020 (gazette; lettered Parts, numbered Chapters, 15 schedules) ----------

CAMA_PDF = ROOT / parsing.CAMA["source_file"]


@lru_cache
def cama():
    return parsing.parse_gazette(parsing.CAMA)


def cama_section(num):
    return [c for c in cama() if c["section"] == num]


@pytest.mark.skipif(not CAMA_PDF.exists(), reason="CAMA PDF not downloaded")
def test_cama_sections_parts_chapters():
    firsts = [c for c in cama() if c["piece"] is None or c["piece"].startswith("1/")]
    assert [c["section"] for c in firsts if c["section"][0].isdigit()] == [str(i) for i in range(1, 871)]
    assert all(c["section_title"] for c in firsts)
    assert cama_section("642")[0]["text"].startswith("The provisions of sections 643 - 648")  # number at the margin
    s18 = cama_section("18")[0]
    assert (s18["part"], s18["chapter"], s18["chapter_title"]) == ("B", "1", "FORMATION OF COMPANY")
    assert cama_section("1")[0]["chapter"] is None and cama_section("1")[0]["part"] == "A"  # Part A has no chapters
    assert cama_section("87")[0]["chapter_title"].endswith("IN EXERCISE OF COMPANY’S POWERS")  # wrapped
    assert cama_section("191")[0]["chapter_title"] == "DEBENTURES"  # next caps line is a cross-heading
    assert cama_section("839")[0]["chapter_title"] == "SUSPENSION OF TRUSTEES, APPOINTMENT OF INTERIM MANAGERS, ETC."  # wrap in 8pt
    assert cama_section("746")[0]["part"] == "C"
    assert not any("ISSUE OF SHARES" in c["text"] for c in cama())  # cross-headings are not text


@pytest.mark.skipif(not CAMA_PDF.exists(), reason="CAMA PDF not downloaded")
def test_cama_titles():
    assert cama_section("5")[0]["section_title"] == "Remuneration and allowances of members"  # s6 note 12.8pt below
    assert cama_section("6")[0]["section_title"] == "Proceedings of the Board"
    assert cama_section("380")[0]["section_title"] == "Form and content of group financial statements"  # "First / Schedule."


@pytest.mark.skipif(not CAMA_PDF.exists(), reason="CAMA PDF not downloaded")
def test_cama_schedules():
    ids = {c["section"] for c in cama() if c["section"].startswith("sch")}
    assert {f"sch{n}" for n in (5, 9, 10, 11, 12, 13, 14, 15)} <= ids and "sch1-p5" in ids and "sch8-p2" in ids
    assert "sch1" not in ids and "sch8" not in ids  # parents whose text all sits under Parts
    p1 = cama_section("sch1-p1")[0]
    assert p1["chapter"] == "First Schedule" and p1["chapter_title"] == "FORM AND CONTENT OF COMPANY’S FINANCIAL STATEMENTS"
    assert cama_section("sch6-p1")[0]["chapter_title"].endswith("AS SMALL COMPANIES")  # 7.7pt second line
    assert cama_section("sch10")[0]["section_title"] == "Powers of Administrator"  # italic sentence-case title
    assert cama_section("sch7-p1")[0]["section_title"] == "Seventh Schedule, Part I"  # bare "PART I"
    assert "cama-2020:s475" in cama_section("sch10")[0]["cross_refs"]
    assert not any("EXPLANATORY" in c["text"] or "I certify" in c["text"] for c in cama())


@pytest.mark.skipif(not (BFA_PDF.exists() and CAMA_PDF.exists()), reason="BFA/CAMA PDF not downloaded")
def test_amendment_backlinks():
    chunks = [dict(c, cross_refs=list(c["cross_refs"])) for c in bfa() + cama()]
    parsing._link_amendments(chunks)
    s78 = [c for c in chunks if c["id"] == "cama-2020:s78"][0]
    assert "bfa-2022:sch1-p1" in s78["cross_refs"]
    p1 = [c for c in chunks if c["id"] == "bfa-2022:sch1-p1"]
    assert p1[1]["cross_refs"] == ["cama-2020:s171", "cama-2020:s181", "cama-2020:s207"]  # back-links don't cascade
    # pieces break between amendments, never inside one (s283's new paragraph (c) stays with its heading)
    assert all(c["text"].split("\n", 1)[1].startswith("Amendment of ") for c in p1)
    assert any("Amendment of section 283" in c["text"] and "removed under section 288" in c["text"] for c in p1)
