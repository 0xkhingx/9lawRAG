"""Parse legislation PDFs into section chunks (see CLAUDE.md for the schema).

Run: python -m ninelawrag.parsing   -> writes data/processed/sections.jsonl
"""
import json
import re
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]
MAX_WORDS = 350  # shortcut: word count stands in for embedding-model tokens; switch to the real tokenizer in Phase 3

CONSTITUTION = {
    "act_id": "constitution-1999",
    "act": "Constitution of the Federal Republic of Nigeria 1999 (as amended)",
    "source_file": "data/raw/constitution-1999.pdf",
}

SECTION_HEAD = re.compile(r"^(\d+[A-Z]*)\.\s*(.*)$")
SUBPART = re.compile(r"^[A-Z]{1,2}\s*[-–—.]")
SUBSECTION_START = re.compile(r"^(\((\d+[A-Z]*|[a-z]{1,2}|[ivx]+)\)|“)")  # (1), (a), (iv), or a “defined term”
CROSS_REF = re.compile(
    r"\b[Ss]ections?\s+((?:\d+[A-Z]*(?:\s*\([0-9a-zA-Z]+\))*(?:\s*(?:,|and|or|to|-)\s*)?)+)"
    r"(\s+of\s+the\s+\w[\w\s,()]*?(?:Act|Law|Decree|Code)\b)?"
)
NOTE_REF = re.compile(r"^\[Sections?\s+(\d+[A-Z]*)")


def _lines(doc):
    """Yield (page_no, kind, text, font, size) for each text line, headers/footers dropped."""
    for pno, page in enumerate(doc, start=1):
        footer_y = page.rect.height - 30
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"]).replace("\t", " ").strip()
                if not text or line["bbox"][1] > footer_y:
                    continue
                span = line["spans"][0]
                yield pno, text, span["font"], round(span["size"])


def _classify(text, font, size):
    bold = "Black" in font or "Heavy" in font
    if bold and size <= 9:
        return "amend_note"  # PLAC's "[Section X is altered by ...]" annotations
    if size == 10 and text.startswith("["):
        return "xref_note"  # marginal cross-reference, e.g. "[Part I First Schedule]"
    if bold and text.startswith("CHAPTER "):
        return "chapter"
    if bold and re.fullmatch(r"PART [IVX]+", text):
        return "part"
    if bold and text == "SCHEDULES":
        return "end"
    if bold and size == 11 and SECTION_HEAD.match(text):
        return "section"
    if bold and size == 11:
        return "bold"
    if "Oblique" in font:
        return "italic"
    return "body"


def _join(lines):
    """Join wrapped lines; keep each subsection/paragraph on its own line."""
    out = []
    for line in lines:
        if out and not SUBSECTION_START.match(line):
            if out[-1].endswith("­"):  # soft hyphen = typesetting line break, not text
                out[-1] = out[-1][:-1] + line
            else:
                out[-1] = out[-1] + ("" if out[-1].endswith("-") else " ") + line
        else:
            out.append(line)
    return "\n".join(re.sub(r"\s+", " ", l).strip() for l in out)


def parse_constitution(pdf_path=None):
    meta = CONSTITUTION
    doc = fitz.open(pdf_path or ROOT / meta["source_file"])
    sections, cur = [], None
    chapter = chapter_title = part = None
    started = False
    pending = None  # which heading the next italic/bold line continues: "chapter" | "part" | "subpart" | "title"

    for pno, text, font, size in _lines(doc):
        kind = _classify(text, font, size)
        if not started:
            started = text.startswith("DO HEREBY MAKE, ENACT")  # end of preamble; the TOC reuses heading styles
            continue
        if kind == "end":
            break
        if kind == "amend_note":
            continue
        if kind == "xref_note":
            if cur and (m := NOTE_REF.match(text)):
                cur["note_refs"].append(m.group(1))
            continue
        if kind == "chapter":
            chapter, chapter_title, part, pending = text.split()[1], None, None, "chapter"
            continue
        if kind == "part":
            part, pending = text.split()[1], "part"
            continue
        if kind == "italic" and pending in ("chapter", "part", "subpart"):
            if pending == "chapter":
                chapter_title = f"{chapter_title} {text}" if chapter_title else text
            elif pending == "part" and SUBPART.match(text):
                pending = "subpart"
            continue
        if kind == "italic" and SUBPART.match(text) and (cur is None or cur["body"]):
            pending = "subpart"
            continue
        if kind == "section":
            num, title = SECTION_HEAD.match(text).groups()
            cur = {
                "section": num, "title_lines": [title] if title else [], "body": [],
                "pages": [pno], "chapter": chapter, "chapter_title": chapter_title,
                "part": part, "note_refs": [],
            }
            sections.append(cur)
            pending = "title"
            continue
        if cur is None:
            continue  # preamble; not chunked yet
        if kind == "bold" and pending == "title" and not text.startswith("("):
            cur["title_lines"].append(text)
            continue
        pending = None
        cur["body"].append(text)
        if pno not in cur["pages"]:
            cur["pages"].append(pno)

    return _to_chunks(meta, sections)


def _cross_refs(text, own, valid, act_id):
    refs = []
    for m in CROSS_REF.finditer(text):
        if m.group(2) and "this Constitution" not in m.group(2):
            continue  # points into another Act
        for num in re.findall(r"(?<![(\w])(\d+[A-Z]*)(?![\w)])", m.group(1)):
            refs.append(num)
    return refs


def _to_chunks(meta, sections):
    act_id = meta["act_id"]
    valid = {s["section"] for s in sections}
    chunks = []
    for s in sections:
        title = _join(s["title_lines"]).replace("\n", " ")
        text = _join(s["body"])
        refs = _cross_refs(text, s["section"], valid, act_id) + s["note_refs"]
        cross_refs = sorted(
            {f"{act_id}:s{r}" for r in refs if r in valid and r != s["section"]},
            key=lambda x: (int(re.match(r"\d+", x.split(":s")[1]).group()), x),
        )
        base = {
            "act_id": act_id, "act": meta["act"],
            "chapter": s["chapter"], "chapter_title": s["chapter_title"], "part": s["part"],
            "section": s["section"], "section_title": title,
            "cross_refs": cross_refs, "source_file": meta["source_file"], "source_pages": s["pages"],
        }
        pieces = _split(text)
        for i, piece in enumerate(pieces, start=1):
            chunk = {"id": f"{act_id}:s{s['section']}", **base}
            if len(pieces) == 1:
                chunk.update(piece=None, text=piece)
            else:
                heading = f"{meta['act']}, Chapter {s['chapter']} ({s['chapter_title']}), Section {s['section']}: {title}"
                chunk.update(piece=f"{i}/{len(pieces)}", text=f"{heading}\n{piece}")
            chunks.append({k: chunk[k] for k in CHUNK_KEYS})
    return chunks


CHUNK_KEYS = ["id", "act_id", "act", "chapter", "chapter_title", "part", "section", "section_title",
              "piece", "text", "cross_refs", "source_file", "source_pages"]


def _split(text):
    """Split at top-level subsection boundaries "(1)", "(2)", ... when the section is too long."""
    if len(text.split()) <= MAX_WORDS:
        return [text]
    units, buf = [], []
    for line in text.split("\n"):
        if re.match(r"^\(\d+[A-Z]*\)", line) and buf:
            units.append("\n".join(buf))
            buf = []
        buf.append(line)
    units.append("\n".join(buf))
    # a single over-long subsection (e.g. s318(1) definitions) falls back to its paragraph lines
    units = [part for u in units for part in (u.split("\n") if len(u.split()) > MAX_WORDS else [u])]
    pieces, cur = [], []
    for u in units:
        if cur and len(" ".join(cur + [u]).split()) > MAX_WORDS:
            pieces.append("\n".join(cur))
            cur = []
        cur.append(u)
    pieces.append("\n".join(cur))
    return pieces


PARSERS = {"constitution-1999": parse_constitution}


def main(out=ROOT / "data/processed/sections.jsonl"):
    chunks = [c for parse in PARSERS.values() for c in parse()]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(chunks)} chunks to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
