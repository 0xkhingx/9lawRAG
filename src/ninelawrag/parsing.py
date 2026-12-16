"""Parse legislation PDFs into chunks (see CLAUDE.md for the schema).

Constitution ids: sections `constitution-1999:s35`, schedules `constitution-1999:sch2-p1`
(Second Schedule, Part I) or `constitution-1999:sch4` (no parts), and `constitution-1999:preamble`.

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

ORDINALS = ["FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH", "NINTH", "TENTH",
            "ELEVENTH", "TWELFTH", "THIRTEENTH", "FOURTEENTH", "FIFTEENTH"]  # CAMA has 15 schedules
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}
SECTION_HEAD = re.compile(r"^(\d+[A-Z]*)\.\s*(.*)$")
SCHEDULE_HEAD = re.compile(rf"^({'|'.join(ORDINALS)}) SCHEDULE$")
SUBPART = re.compile(r"^[A-Z]{1,2}\s*[-–—.]")
SUBSECTION_START = re.compile(r"^(\((\d+[A-Z]*|[a-z]{1,2}|[ivx]+)\)|“)")  # (1), (a), (iv), or a “defined term”
CROSS_REF = re.compile(
    r"\b[Ss]ections?\s+((?:\d+[A-Z]*(?:\s*\([0-9a-zA-Z]+\))*(?:\s*(?:,|and|or|to|-)\s*)?)+)"
    r"(\s+(?:respectively\s+)?of\s+the\s+\w[\w\s,()]*?(?:Act|Law|Decree|Code)\b)?"
)
SCHEDULE_REF = re.compile(
    r"(?:\bParts?\s+([IVX]+(?:\s*(?:,|and)\s*[IVX]+)*)\s*(?:,\s*)?(?:of\s+)?(?:the\s+)?(?:said\s+)?)?"
    rf"\b({'|'.join(o.title() for o in ORDINALS)})\s+Schedule"
)
PARA_GAP = 20  # wrapped lines are 15pt apart, paragraphs 30pt


def _lines(doc):
    """Yield (page_no, text, font, size, x, y, last_font) per text line, running headers/footers dropped.

    A line whose spans have a wide horizontal gap is yielded as separate pieces (table cells on one line).
    """
    for pno, page in enumerate(doc, start=1):
        footer_y = page.rect.height - 30
        for block in page.get_text("rawdict")["blocks"]:
            for line in block.get("lines", []):
                if line["bbox"][1] > footer_y:
                    continue
                # split where two visible characters are >25pt apart (e.g. "Adamawa      Demsa, ...")
                groups, last_x1 = [[]], None
                for span in line["spans"]:
                    for ch in span["chars"]:
                        visible = ch["c"].strip()
                        if visible and last_x1 is not None and ch["bbox"][0] - last_x1 > 25:
                            groups.append([])
                        groups[-1].append((ch["c"], span, ch["bbox"][0]))
                        if visible:
                            last_x1 = ch["bbox"][2]
                for chars in groups:
                    text = "".join(c for c, _, _ in chars).replace("\t", " ").strip()
                    if not text:
                        continue
                    shown = [(span, x) for c, span, x in chars if c.strip()]
                    first, x0 = shown[0]
                    raw = "".join(c for c, _, _ in chars).replace("\t", " ")
                    lead = len(raw) - len(raw.lstrip())
                    words = [(i - lead, x) for i, (c, _, x) in enumerate(chars)
                             if c.strip() and (i == 0 or not chars[i - 1][0].strip()) and i >= lead]
                    yield (pno, text, first["font"], round(first["size"]), x0, line["bbox"][1],
                           shown[-1][0]["font"], words)


def _classify(text, font, size):
    bold = "Black" in font or "Heavy" in font
    if "Heavy" in font and size >= 12:
        return "stop"  # PLAC back page
    if bold and size <= 9:
        return "amend_note"  # PLAC's "[Section X is altered by ...]" annotations
    if (size == 10 and (text.startswith("[") or text.endswith("]"))) or re.fullmatch(r"\[[^\]]*\]", text):
        return "xref_note"  # marginal cross-reference, e.g. "[Part I First Schedule]"
    if bold and text.startswith("CHAPTER "):
        return "chapter"
    if bold and re.fullmatch(r"PART [IVX]+", text):
        return "part"
    if bold and text == "SCHEDULES":
        return "schedules"
    if bold and SCHEDULE_HEAD.match(text):
        return "schedule"
    if bold and size == 11 and SECTION_HEAD.match(text):
        return "section"
    if bold and size == 11:
        return "bold"
    if "Oblique" in font:
        return "italic"
    return "body"


def _append(prev, line):
    """Join a wrapped line onto the previous one."""
    if prev.endswith("­"):  # soft hyphen = typesetting line break, not text
        return prev[:-1] + line
    return prev + ("" if prev.endswith("-") else " ") + line


def _join(lines):
    """Join wrapped lines; keep each subsection/paragraph on its own line."""
    out = []
    for line in lines:
        if out and not SUBSECTION_START.match(line):
            out[-1] = _append(out[-1], line)
        else:
            out.append(line)
    return "\n".join(re.sub(r"\s+", " ", l).strip() for l in out)


def _new_unit(suffix, pages, **fields):
    return {"suffix": suffix, "lines": [], "title_lines": [], "body": [], "pages": pages,
            "note_refs": [], **fields}


def parse_constitution(pdf_path=None):
    meta = CONSTITUTION
    doc = fitz.open(pdf_path or ROOT / meta["source_file"])
    units, cur = [], None
    chapter = chapter_title = part = None
    mode = "toc"  # toc -> preamble -> body -> schedules
    pending = None  # what the next italic/bold line continues: "chapter" | "part" | "subpart" | "title" | "sched_title" | "part_title"
    sched = sched_title = None
    sched_notes, last_title_y = [], None

    for line in _lines(doc):
        pno, text, font, size, x, y, last_font, _ = line
        kind = _classify(text, font, size)
        if kind == "stop":
            break
        if mode == "toc":
            if text.startswith("WE the people"):  # the TOC reuses heading styles, so key on the preamble text
                mode = "preamble"
                cur = _new_unit("preamble", [pno], chapter=None, chapter_title=None, part=None,
                                section="preamble", title="Preamble")
                units.append(cur)
                cur["lines"].append(line)
            continue
        if mode == "preamble":
            if kind != "chapter":
                cur["lines"].append(line)
                continue
            mode, cur = "body", None
        if kind == "amend_note":
            continue
        if kind == "xref_note":
            target = cur["note_refs"] if cur else sched_notes
            target.append(text)
            continue
        if kind == "schedules":
            mode, cur = "schedules", None
            continue

        if mode == "body":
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
                cur = _new_unit(f"s{num}", [pno], chapter=chapter, chapter_title=chapter_title,
                                part=part, section=num)
                cur["title_lines"] = [title] if title else []
                units.append(cur)
                pending = "title"
                continue
            if cur is None:
                continue
            if kind == "bold" and pending == "title" and not text.startswith("("):
                cur["title_lines"].append(text)
                continue
            pending = None
            cur["body"].append(text)
            if pno not in cur["pages"]:
                cur["pages"].append(pno)
            continue

        # --- schedules ---
        if kind == "schedule":
            sched = ORDINALS.index(SCHEDULE_HEAD.match(text).group(1)) + 1
            sched_title, part, cur, sched_notes = None, None, None, []
            pending, last_title_y = "sched_title", y
            continue
        if kind == "part":
            part = text.split()[1]
            cur = _new_unit(f"sch{sched}-p{ROMAN[part]}", [pno], chapter=f"{ORDINALS[sched - 1].title()} Schedule",
                            chapter_title=sched_title, part=part, section=f"sch{sched}-p{ROMAN[part]}")
            cur["note_refs"] = list(sched_notes)
            units.append(cur)
            pending, last_title_y = "part_title", y
            continue
        if kind == "italic" and pending in ("sched_title", "part_title"):
            is_first = not (cur["title_lines"] if pending == "part_title" else sched_title)
            if text != "Item" and (is_first or y - last_title_y <= 18):  # wrapped title line; "Item" is a column label
                if pending == "sched_title":
                    sched_title = f"{sched_title} {text}" if sched_title else text
                else:
                    cur["title_lines"].append(text)
                last_title_y = y
                continue
        pending = None
        if cur is None:  # schedule without parts
            cur = _new_unit(f"sch{sched}", [pno], chapter=f"{ORDINALS[sched - 1].title()} Schedule",
                            chapter_title=sched_title, part=None, section=f"sch{sched}")
            cur["note_refs"] = list(sched_notes)
            units.append(cur)
        cur["lines"].append(line)
        if pno not in cur["pages"]:
            cur["pages"].append(pno)

    return _to_chunks(meta, units)


NDPA = {
    "act_id": "ndpa-2023",
    "act": "Nigeria Data Protection Act 2023",
    "source_file": "data/raw/ndpa-2023.pdf",
}

GAZETTE_SECTION = re.compile(r"^(\d+[A-Z]*)\.\s*[—–-]?\s*(.*)$")


def parse_gazette(meta, pdf_path=None):
    """Federal Government Printer layout: bold "N.—(1)" section starts, titles as 9pt margin notes,
    paragraphs marked by first-line indent, one trailing SCHEDULE."""
    doc = fitz.open(pdf_path or ROOT / meta["source_file"])
    units, cur, notes, toc_lines = [], None, [], []
    part = part_title = chapter = chapter_title = None
    started = part_pending = chapter_pending = sched_title_pending = False

    for line in _lines(doc):
        pno, text, font, size, x, y, last_font, _ = line
        if y < 145:
            continue  # running header ("A 723  2022 No. 37" / short title)
        if ((part_pending or sched_title_pending) and text.isupper() and cur is not None
                and cur["suffix"].startswith("sch")):
            pass  # wrapped schedule (Part) title printed small (BFA Part XII, CAMA Sixth Schedule "AS SMALL COMPANIES")
        elif chapter_pending and text.isupper():
            pass  # wrapped chapter title printed small (CAMA Part F Chapter 4 "OF INTERIM MANAGERS, ETC.")
        elif size < 10.5 and started or size < 9.5:
            notes.append((pno, y, text))  # margin note = section title (9pt, some 10pt); may precede the body in reading order
            continue
        if not started:
            started = text.startswith("ENACTED by")  # skips the arrangement of sections and long title
            toc_lines.append((pno, y, text))
            continue
        if re.match(r"^I,? certify,? in accordance with", text):
            break  # Clerk's certificate, explanatory memorandum and assent table follow
        if m := re.match(r"^PART ([IVX]+|[A-H])\s*[—–:-]?\s*(.*)$", text):  # CAMA body Parts are lettered A-G
            part, part_title, part_pending = m.group(1), m.group(2), True
            chapter = chapter_title = None
            if cur is not None and cur["suffix"].startswith("sch"):  # BFA: one schedule Part per amended Act
                sch = cur["suffix"].split("-")[0]
                sched_title = cur.get("sched_title", " ".join(cur["title_lines"]))  # carried to every Part
                sched_title_pending = False
                cur = {**cur, "suffix": f"{sch}-p{_roman(part)}", "section": f"{sch}-p{_roman(part)}", "part": part,
                       "sched_title": sched_title,
                       "title_lines": [m.group(2)], "paras": [], "pages": [pno], "note_refs": []}
                units.append(cur)
            continue
        if m := re.fullmatch(rf"(?:({'|'.join(ORDINALS)}) )?SCHEDULE", text):
            n = ORDINALS.index(m.group(1)) + 1 if m.group(1) else 1
            existing = [u for u in units if u["suffix"] == f"sch{n}"]
            if existing:  # heading repeated above each form: keep adding to the same schedule
                cur = existing[0]
                continue
            cur = {"suffix": f"sch{n}", "section": f"sch{n}", "part": None, "title_lines": [], "paras": [],
                   "pages": [pno], "note_refs": [], "start": None,
                   "name": f"{m.group(1).title()} Schedule" if m.group(1) else "Schedule"}
            units.append(cur)
            sched_title_pending = True
            continue
        in_schedule = cur is not None and cur["suffix"].startswith("sch")
        if not in_schedule and (m := re.match(r"^CHAPTER (\d+)\s*[—–-]\s*(.*)$", text)):
            chapter, chapter_title = m.group(1), m.group(2).strip()
            # a long or dangling title wraps ("...OF THE COMPANY IN" / "EXERCISE OF ..."); after a short one the next
            # capitals line is a cross-heading ("CHAPTER 9—DEBENTURES" / "CREATION OF DEBENTURE ...")
            chapter_pending = len(text) >= 45 or bool(re.search(r"(\bOF|\bIN|\bAND|[:,])$", text))
            part_pending = False
            continue
        if chapter_pending and text.isupper():
            chapter_title += " " + text
            chapter_pending = False
            continue
        chapter_pending = False
        if text == "SCHEDULES":
            continue  # CAMA's heading over its fifteen schedules
        margin = 96 if pno % 2 else 163  # shortcut: body margin of these gazettes' facing pages; derive per page for other prints
        # a section starts with the next expected number on an indented line; bold is unreliable (Electoral s74, s150)
        # and so is the indent (CAMA s642 sits at the margin), but the number must be the next one
        if (not in_schedule and (m := GAZETTE_SECTION.match(text)) and (x - margin >= 20 or abs(x - margin) < 3)
                and _is_next(m.group(1), cur)):
            cur = {"suffix": f"s{m.group(1)}", "section": m.group(1), "part": part, "part_title": part_title,
                   "chapter": chapter, "chapter_title": chapter_title,
                   "title_lines": [], "paras": [m.group(2)], "pages": [pno], "note_refs": [], "start": (pno, y)}
            units.append(cur)
            part_pending = False
            continue
        if part_pending and text.isupper():
            part_title += " " + text  # wrapped part heading
            if cur is not None and cur["part"] and cur["suffix"].startswith("sch"):
                cur["title_lines"].append(text)
            continue
        part_pending = False
        if not in_schedule and text.isupper() and len(text) > 3 and x - margin > 20:
            continue  # centred cross-heading ("ISSUE OF SHARES"): a heading, not statute text
        if cur is None:
            continue
        if pno not in cur["pages"]:
            cur["pages"].append(pno)
        if in_schedule:
            if re.match(r"^Sections?\s+\d", text) and not cur["paras"]:
                cur["note_refs"].append(text)  # "Section 8(3)": the section this schedule hangs off
                continue
            if sched_title_pending and (
                    text.isupper() and not re.match(r"^(SECTION [A-Z]|FORM (?:[A-Z]+\.\s*)?\d)", text)  # forms are content
                    # CAMA Sch 8-15: italic sentence-case title right under the heading, wrapping 13-14pt down
                    or "Italic" in font and (not cur["title_lines"] or y - cur.get("title_y", y) <= 15)):
                cur["title_lines"].append(text)
                cur["title_y"] = y
                continue
            sched_title_pending = False
            if (font.endswith("F2") or "Italic" in font) and x - margin > 40:
                cur["paras"].append(text)  # centred italic sub-heading (italic defined terms sit at the indent)
                cur["heading_line"] = True
                continue
        after_heading = cur.pop("heading_line", False)
        if x - margin >= 20 or after_heading or not cur["paras"]:
            cur["paras"].append(text)  # first lines are indented ~24pt, wrapped lines ~12pt
        else:
            cur["paras"][-1] = _append(cur["paras"][-1], text)

    _attach_margin_titles(units, notes)
    toc = _toc_titles(toc_lines)
    units = [u for u in units if u["paras"]]  # a schedule whose text all sits under its Parts (BFA)
    for u in units:
        if not u["title_lines"] and u["section"] in toc:
            u["title_lines"] = [toc[u["section"]]]  # e.g. NDPA s39 has no margin note in the gazette
        u["text"] = "\n".join(re.sub(r"\s+", " ", p).strip() for p in u["paras"])
        u["lines"], u["body"] = [], []
        if u["suffix"].startswith("sch"):
            u.update(chapter=u["name"], chapter_title=u.get("sched_title") or None)
            if not "".join(u["title_lines"]).strip():
                u["title_lines"] = [f"{u['name']}, Part {u['part']}" if u["part"] else u["name"]]  # bare "PART I"
            title = " ".join(u["title_lines"])
            u["heading"] = (f"{meta['act']}, {u['name']}" + (f" ({u['chapter_title']})" if u["chapter_title"] else "")
                            + (f", Part {u['part']}" if u["part"] else "") + f": {title}")
        else:
            u["heading"] = (f"{meta['act']}, " + (f"Part {u['part']} ({u['part_title']}), " if u["part"] else "")
                            + (f"Chapter {u['chapter']} ({u['chapter_title']}), " if u["chapter"] else "")
                            + f"Section {u['section']}: {' '.join(u['title_lines'])}")
    chunks = _to_chunks(meta, units)
    if meta.get("schedule_amends_other_acts"):
        amends = meta.get("amends", {})
        for c in chunks:  # "section 6" / "this Act" in amending text mean the amended Act, not this one
            if c["section"].startswith("sch"):
                target = amends.get(c["section"])  # in-corpus Act this Part amends: link its "Amendment of section N"
                c["cross_refs"] = sorted({f"{target}:s{n}" for n in re.findall(r"^Amendment of section (\d+[A-Z]*)$",
                                                                                c["text"], re.M)}, key=_ref_key) if target else []
    return chunks


def _link_amendments(chunks):
    """Add the reverse of every cross-Act link: an amended CAMA section points back to the BFA Part amending it."""
    by_id = {}
    for c in chunks:
        by_id.setdefault(c["id"], []).append(c)
    # collect first: adding back-links while scanning would make them look like new cross-Act links
    pairs = [(c["id"], ref) for c in chunks for ref in c["cross_refs"] if not ref.startswith(c["act_id"] + ":")]
    for source, ref in pairs:
        for target in by_id.get(ref, []):
            target["cross_refs"] = sorted(set(target["cross_refs"]) | {source}, key=_ref_key)


def _roman(s):
    vals = {"I": 1, "V": 5, "X": 10, "L": 50}
    return sum(-vals[a] if vals[a] < vals.get(b, 0) else vals[a] for a, b in zip(s, s[1:] + " "))


def _is_next(num, cur):
    """True if section `num` follows the current one (12 -> 13, 12 -> 12A, 12A -> 13)."""
    if cur is None:
        return num == "1"
    prev = int(re.match(r"\d+", cur["section"]).group())
    base, letter = re.match(r"(\d+)([A-Z]*)", num).groups()
    return int(base) == prev + 1 and not letter or (int(base) == prev and bool(letter))


def _toc_titles(lines):
    """Arrangement of sections -> {number: title}; the number may be its own text line ("23." + title)."""
    toc = {}
    for pno, y, text in lines:
        if m := re.match(r"^(\d+[A-Z]*)\.\s+(.+)$", text):
            toc.setdefault(m.group(1), m.group(2).strip())
        elif m := re.fullmatch(r"(\d+[A-Z]*)\.", text):
            same_row = [t for p, yy, t in lines if p == pno and abs(yy - y) < 2 and t != text]
            if same_row:
                toc.setdefault(m.group(1), same_row[0].strip())
    return toc


CITATION_NOTE = re.compile(rf"^(Act No\.|Cap\.|({'|'.join(o.title() for o in ORDINALS)}) Schedule)")


def _attach_margin_titles(units, notes):
    """Give each margin-note line to the section starting at or just above it on the same page.

    A note begins level with its section and wraps downward; notes with no section beside them
    ("Commencement.") are dropped.
    """
    starts = [u for u in units if u.get("start")]
    start_ys = {(u["start"][0], round(u["start"][1])) for u in starts}
    groups = []  # [page, top_y, last_y, text]
    for pno, y, text in sorted(notes):
        # title lines are 10.8-13.8pt apart (BFA s6); a citation ("Act No. 4, 2014", "First / Schedule") is caught by
        # CITATION_NOTE; a line level with a section start begins that section's title (CAMA s5/s6 notes are 12.8pt apart)
        level_with_start = any(p == pno and abs(y - sy) <= 3 for p, sy in start_ys)
        if (groups and groups[-1][0] == pno and y - groups[-1][2] <= 14 and not CITATION_NOTE.match(text)
                and not level_with_start):
            g = groups[-1]
            if g[3].endswith("-"):  # "Commence-" + "ment." joins; "Vice-" + "Chairman" keeps its hyphen
                g[3] = g[3] + text if text[:1].isupper() else g[3][:-1] + text
            else:
                g[3] = f"{g[3]} {text}"
            g[2] = y
        else:
            groups.append([pno, y, y, text])
    for pno, top, _, text in groups:
        level = [u for u in starts if u["start"][0] == pno and abs(top - u["start"][1]) <= 10]
        if level:  # a group lower down is a statute citation ("Act No. 4, 2014"), not a title
            text = re.sub(rf"\s+({'|'.join(o.title() for o in ORDINALS)}) Schedule\.?$", "", text)  # "... Second / Schedule"
            level[0]["title_lines"] = [text.rstrip(". ")]


def _rel_x(pno, x):
    return x - (141.7 if pno % 2 == 0 else 56.7)  # facing pages: left margin alternates


def _paras(lines, tables=False):
    """Turn raw schedule/preamble lines into (level, text) paragraphs.

    level 0 = italic sub-heading, 1 = numbered item, 2 = other paragraph.
    With tables=True, a row of 2+ italic headers on one line starts a table; rows become "a | b | c".
    """
    paras, prev, i = [], None, 0
    while i < len(lines):
        pno, text, font, size, x, y, last_font, _ = lines[i]
        kind = _classify(text, font, size)
        same_row = [l for l in lines[i:] if l[0] == pno and abs(l[5] - y) < 2 and "Oblique" in l[2]]
        if tables and kind == "italic" and len(same_row) >= 2:
            i, rows = _table(lines, i, same_row)
            paras += [(2, r) for r in rows]
            prev = None
            continue
        item = kind in ("section", "bold") and SECTION_HEAD.match(text)
        bold = kind in ("section", "bold")
        new = (prev is None or kind == "italic" or prev[2] == "italic" or item
               or (prev[3] and not bold)  # end of an all-bold item title, e.g. "1. Conflict of interest with duty"
               or SUBSECTION_START.match(text) or (pno == prev[0] and y - prev[1] > PARA_GAP))
        if new:
            paras.append([0 if kind == "italic" else 1 if item else 2, text])
        else:
            paras[-1][1] = _append(paras[-1][1], text)
        prev = (pno, y, kind, "Black" in last_font or "Heavy" in last_font)
        i += 1
    return [(lvl, re.sub(r"\s+", " ", t).strip()) for lvl, t in paras]


def _table(lines, i, header):
    """Rebuild a table. A row starts where a first-column line shares its y with a last-column line."""
    starts = sorted(_rel_x(l[0], l[4]) for l in header)
    bounds = [s - 3 for s in starts[1:]]  # a column begins where its header begins; cell text never starts left of it
    col = lambda l: sum(_rel_x(l[0], l[4]) > b for b in bounds)
    rows = [[l[1] for l in sorted(header, key=lambda l: l[4])]]
    i += len(header)
    body = []
    while i < len(lines) and _classify(lines[i][1], lines[i][2], lines[i][3]) == "body":
        l = lines[i]
        # a cell can run into the next column on the same text line ("Adamawa Demsa, ..."): cut at column edges
        cuts, current = [(0, l[4])], col(l)
        for idx, wx in l[7]:
            c = sum(_rel_x(l[0], wx) > b for b in bounds)
            if c > current:
                cuts.append((idx, wx))
                current = c
        for (start, x), (end, _) in zip(cuts, cuts[1:] + [(len(l[1]), None)]):
            if seg := l[1][start:end].strip():
                body.append((l[0], seg, l[2], l[3], x, l[5], l[6], []))
        i += 1
    last = len(starts) - 1
    anchors = {(l[0], round(l[5])) for l in body if col(l) == last}
    cells = None
    for l in sorted(body, key=lambda l: (l[0], l[5], l[4])):
        if col(l) == 0 and any(p == l[0] and abs(ay - l[5]) < 2 for p, ay in anchors):
            cells = [[] for _ in starts]
            rows.append(cells)
        if cells is not None:
            cells[col(l)].append(l[1])
    out = []
    for r in rows:
        if isinstance(r[0], list):
            r = [" ".join(_join(c).split("\n")) if c else "" for c in r]
        out.append(" | ".join(r))
    return i, out


def _note_refs(note):
    """Pull section numbers out of a "[Section(s) ...]" note."""
    if not re.match(r"^\[?Sections?\b", note):
        return []
    body = re.sub(r"\([0-9a-zA-Z]+\)", "", note)
    return re.findall(r"\b(\d+[A-Z]*)\b", body)


def _cross_refs(text, own, valid, act_id):
    refs = []
    for m in CROSS_REF.finditer(text):
        if m.group(2) and " this " not in m.group(2):  # "of this Constitution/Act" stays in-act
            continue  # points into another Act
        for num in re.findall(r"(?<![(\w])(\d+[A-Z]*)(?![\w)])", m.group(1)):
            refs.append(num)
    return refs


def _schedule_refs(text, sched_ids):
    """Map "Part I of the Second Schedule" / "[Fourth Schedule]" to schedule chunk ids."""
    out = [s for s in sched_ids if re.search(r"\bthe Schedule to this Act\b", text)]  # acts with one schedule
    for m in SCHEDULE_REF.finditer(text):
        n = ORDINALS.index(m.group(2).upper()) + 1
        parts = re.findall(r"[IVX]+", m.group(1) or "")
        wanted = [f"sch{n}-p{ROMAN[p]}" for p in parts if p in ROMAN] or [
            s for s in sched_ids if s == f"sch{n}" or s.startswith(f"sch{n}-")]
        out += [s for s in wanted if s in sched_ids]
    return out


def _ref_key(ref):
    suffix = ref.split(":", 1)[1]
    m = re.match(r"s(\d+)", suffix)
    return (0, int(m.group(1)), suffix) if m else (1, 0, suffix)


def _to_chunks(meta, units):
    act_id = meta["act_id"]
    valid = {u["section"] for u in units if u["suffix"].startswith("s") and not u["suffix"].startswith("sch")}
    sched_ids = {u["suffix"] for u in units if u["suffix"].startswith("sch")}
    chunks = []
    for u in units:
        if u["lines"]:  # schedules and preamble
            paras = _paras(u["lines"], tables=u["suffix"].startswith("sch1"))
            title = (_join(u["title_lines"]).replace("\n", " ") or u.get("title") or u["chapter_title"]
                     or f"{u['chapter']}, Part {u['part']}")  # e.g. First Schedule Part II has no printed title
            heading = f"{meta['act']}, {u['chapter']}" + (f", Part {u['part']}" if u["part"] else "") + f": {title}"
            pieces = _split_paras(paras)
            text = "\n".join(t for _, t in paras)
        else:
            title = _join(u["title_lines"]).replace("\n", " ")
            text = u.get("text") or _join(u["body"])
            heading = u.get("heading") or (
                f"{meta['act']}, Chapter {u['chapter']} ({u['chapter_title']}), Section {u['section']}: {title}")
            pieces = _split(text)
        refs = _cross_refs(text, u["section"], valid, act_id) + [r for n in u["note_refs"] for r in _note_refs(n)]
        sch_refs = _schedule_refs(text + "\n" + "\n".join(u["note_refs"]), sched_ids)
        cross_refs = sorted(
            {f"{act_id}:s{r}" for r in refs if r in valid and r != u["section"]}
            | {f"{act_id}:{s}" for s in sch_refs if s != u["suffix"]},
            key=_ref_key,
        )
        base = {
            "act_id": act_id, "act": meta["act"],
            "chapter": u["chapter"], "chapter_title": u["chapter_title"], "part": u["part"],
            "section": u["section"], "section_title": title,
            "cross_refs": cross_refs, "source_file": meta["source_file"], "source_pages": u["pages"],
        }
        for i, piece in enumerate(pieces, start=1):
            chunk = {"id": f"{act_id}:{u['suffix']}", **base}
            if len(pieces) == 1:
                chunk.update(piece=None, text=piece)
            else:
                chunk.update(piece=f"{i}/{len(pieces)}", text=f"{heading}\n{piece}")
            chunks.append({k: chunk[k] for k in CHUNK_KEYS})
    return chunks


CHUNK_KEYS = ["id", "act_id", "act", "chapter", "chapter_title", "part", "section", "section_title",
              "piece", "text", "cross_refs", "source_file", "source_pages"]


def _pack(units):
    """Greedily pack text units into pieces of at most MAX_WORDS (a single oversize unit stays whole)."""
    pieces, cur = [], []
    for u in units:
        if cur and len(" ".join(cur + [u]).split()) > MAX_WORDS:
            pieces.append("\n".join(cur))
            cur = []
        cur.append(u)
    pieces.append("\n".join(cur))
    return pieces


def _split(text):
    """Split at top-level subsection boundaries "(1)", "(2)", ... when the section is too long.

    BFA schedule Parts split at their "Amendment of section N" headings, so an amendment stays in one piece."""
    if len(text.split()) <= MAX_WORDS:
        return [text]
    units, buf = [], []
    for line in text.split("\n"):
        if re.match(r"^(\(\d+[A-Z]*\)|Amendment of )", line) and buf:
            units.append("\n".join(buf))
            buf = []
        buf.append(line)
    units.append("\n".join(buf))
    # a single over-long subsection (e.g. s318(1) definitions) falls back to its paragraph lines
    units = [part for u in units for part in (u.split("\n") if len(u.split()) > MAX_WORDS else [u])]
    return _pack(units)


def _split_paras(paras, level=0):
    """Split schedule paragraphs at sub-headings, then numbered items, then single paragraphs."""
    text = "\n".join(t for _, t in paras)
    if len(text.split()) <= MAX_WORDS or level > 2:
        return [text] if level == 0 else [text]
    groups = []
    for lvl, t in paras:
        if lvl <= level or not groups:
            groups.append([])
        groups[-1].append((lvl, t))
    if len(groups) == 1:
        return _split_paras(paras, level + 1)
    units = [u for g in groups for u in (_split_paras(g, level + 1)
                                         if len(" ".join(t for _, t in g).split()) > MAX_WORDS else
                                         ["\n".join(t for _, t in g)])]
    return _pack(units)


ELECTORAL = {
    "act_id": "electoral-act-2026",
    "act": "Electoral Act 2026",
    "source_file": "data/raw/electoral-act-2026.pdf",
}

LABOUR = {
    "act_id": "labour-act",
    "act": "Labour Act, Cap. L1, Laws of the Federation of Nigeria 2004",
    "source_file": "data/raw/labour-act.pdf",
}

# OCR slips in section numbers: "1 6.", "4 7 _", "87," ; checked by _is_next, so loose is safe
LFN_SECTION = re.compile(r"^(\d(?:\s?\d)*)\s*[._,]\s*(.*)$")
# OCR reads the subsection label "(1)" as "(I)", "(!)" or "( 1)"
OCR_LABEL = re.compile(r"^\(\s*(?:[I!l]|(\d+))\s*\)")


def parse_lfn(meta, pdf_path=None):
    """LFN 2004 revised-edition scan (PLAC OCR layer): "N. Title" at the body margin, subsections
    indented, italic centred Part titles and group headings, one trailing SCHEDULE, then
    subsidiary legislation (not parsed)."""
    doc = fitz.open(pdf_path or ROOT / meta["source_file"])
    units, cur = [], None
    part = part_title = None
    part_y = None  # y of the last Part-title line while the title may still wrap
    started = False

    for pno, page in enumerate(doc, start=1):
        lines = [(round(l["bbox"][0], 1), l["bbox"][1], "".join(s["text"] for s in l["spans"]).strip(),
                  l["spans"][0]["font"])
                 for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])]
        lines = [l for l in lines if l[2] and 35 < l[1] < 630]  # running head "CAP. L1 / Labour Act", footer "L1-5 [Issue 1]"
        if not lines:
            continue
        margin = min(x for x, *_ in lines)  # facing pages: left margin alternates (~60 / ~87)
        rows = []  # OCR puts a "(a)" label 0.5pt below its text: merge lines on the same row
        for l in sorted(lines, key=lambda l: (l[1], l[0])):
            if rows and abs(l[1] - rows[-1][-1][1]) < 3:
                rows[-1].append(l)
            else:
                rows.append([l])
        rows = [sorted(r) for r in rows]
        for row in rows:
            x, y, _, font = row[0]
            text = " ".join(l[2] for l in row)
            if not started:
                started = pno > 3 and text == "PART I"  # skips the arrangement of sections and long title
                if started:
                    part, part_y = "I", y
                continue
            if text.startswith("CHAPTER"):  # "CHAPTER L1 / LABOUR ACT / SUBSIDIARY LEGISLATION" follows the Act
                return _lfn_chunks(meta, units)
            if re.fullmatch(r"\[[^\]]*\]?", text):
                if cur is not None and cur["suffix"] == "sch1" and not cur["paras"]:
                    cur["note_refs"].append(text.strip("[]"))  # "[Section 90.]": the section the schedule hangs off
                    part_y = y
                continue  # LFN amendment note, e.g. "[1989 No. 25.]"
            if m := re.fullmatch(r"PART ([IVXl]+)", text):  # OCR: "PART Ill"
                part, part_title, part_y = m.group(1).replace("l", "I"), None, y
                continue
            if text == "SCHEDULE":
                cur = {"suffix": "sch1", "section": "sch1", "part": None, "title_lines": [], "paras": [],
                       "pages": [pno], "name": "Schedule", "note_refs": []}
                units.append(cur)
                part_y = y
                continue
            in_schedule = cur is not None and cur["suffix"] == "sch1"
            if "Italic" in font and x - margin > 30:  # centred italic: Part title, group heading or schedule title
                title = cur["title_lines"] if in_schedule else ([part_title] if part_title else [])
                # first italic line under PART/SCHEDULE is its title; it wraps 11pt down, a group heading sits 20pt+ below
                if part_y is not None and y - part_y < (15 if title else 30):
                    if in_schedule:
                        cur["title_lines"].append(text)
                    else:
                        part_title = f"{part_title} {text}" if part_title else text
                    part_y = y
                else:
                    part_y = None  # group heading ("Protection of wages"): not part of the text
                continue
            part_y = None
            m = LFN_SECTION.match(text)
            if not in_schedule and m and x - margin < 6 and _is_next(m.group(1).replace(" ", ""), cur):
                cur = {"suffix": f"s{m.group(1).replace(' ', '')}", "section": m.group(1).replace(" ", ""),
                       "part": part, "part_title": part_title, "title_lines": [m.group(2)], "paras": [],
                       "pages": [pno]}
                units.append(cur)
                continue
            if cur is None:
                continue
            if pno not in cur["pages"]:
                cur["pages"].append(pno)
            text = re.sub(r"^\(\s+", "(", OCR_LABEL.sub(lambda m: f"({m.group(1) or 1})", text))
            # a paragraph's first line is indented 14-26pt; wrapped lines sit at the margin, or ~42pt in under a "(a)"
            if (10 <= x - margin <= 35 or SUBSECTION_START.match(text) or not cur["paras"]
                    or (in_schedule and m)):
                cur["paras"].append(text)
            else:
                cur["paras"][-1] = _append_ocr(cur["paras"][-1], text)
    raise ValueError("no CHAPTER re-heading after the Act: end of the Act not found")


def _append_ocr(prev, line):
    # shortcut: a line-end hyphen before a lowercase letter is a typesetting break ("pay-" + "able");
    # this would wrongly join a real compound split at the line end ("self-" + "employed"), fix per case in the spot-check
    if prev.endswith("-") and line[:1].islower():
        return prev[:-1] + line
    return prev + " " + line


def _ocr_fixes(act_id):
    """Reviewed (wrong, right) pairs from data/ocr-fixes/<act_id>.tsv."""
    path = ROOT / "data/ocr-fixes" / f"{act_id}.tsv"
    rows = [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l and l != "#" and not l.startswith("# ")]
    return [(re.compile(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])" if w.isalpha() else re.escape(w)), r)
            for w, r in rows]


def _fix_ocr(text, fixes):
    text = re.sub(r"(\w)~ (\w)", r"\1\2", text)  # "con~ formity": "~" is OCR for a line-break hyphen
    text = re.sub(r"~(?=\n|$)", "-", text)  # "any person~" before a list: the dash
    text = re.sub(r"(\b(?:sub)?section(?:\s+\d+[A-Z]?)?\s+)\([Il!]\)", r"\1(1)", text)  # "subsection (I)", "section 55 (I)"
    for pattern, right in fixes:
        text = pattern.sub(lambda _: right, text)
    return text


def _lfn_chunks(meta, units):
    fixes = _ocr_fixes(meta["act_id"])
    for u in units:
        u["text"] = _fix_ocr("\n".join(re.sub(r"\s+", " ", p).strip() for p in u["paras"]), fixes)
        u.update(lines=[], body=[], note_refs=u.get("note_refs", []))
        title = _fix_ocr(" ".join(u["title_lines"]), fixes).rstrip(". ")
        u["title_lines"] = [title]
        if u["suffix"] == "sch1":
            u.update(chapter=u["name"], chapter_title=None)
            u["heading"] = f"{meta['act']}, {u['name']}: {title}"
        else:
            u.update(chapter=None, chapter_title=None)
            u["heading"] = f"{meta['act']}, Part {u['part']} ({u['part_title']}), Section {u['section']}: {title}"
    return _to_chunks(meta, units)


BFA = {
    "act_id": "bfa-2022",
    "act": "Business Facilitation (Miscellaneous Provisions) Act 2022",
    "source_file": "data/raw/bfa-2022.pdf",
    "schedule_amends_other_acts": True,
    "amends": {"sch1-p1": "cama-2020"},  # the other 20 amended Acts are outside the corpus
}

CAMA = {
    "act_id": "cama-2020",
    "act": "Companies and Allied Matters Act 2020",
    "source_file": "data/raw/cama-2020.pdf",
}

PARSERS = {
    "constitution-1999": parse_constitution,
    "ndpa-2023": lambda: parse_gazette(NDPA),
    "electoral-act-2026": lambda: parse_gazette(ELECTORAL),
    "labour-act": lambda: parse_lfn(LABOUR),
    "bfa-2022": lambda: parse_gazette(BFA),
    "cama-2020": lambda: parse_gazette(CAMA),
}


def main(out=ROOT / "data/processed/sections.jsonl"):
    chunks = [c for parse in PARSERS.values() for c in parse()]
    _link_amendments(chunks)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(chunks)} chunks to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
