"use client";

import { useEffect, useRef, useState } from "react";
import { actOf, getSection, paragraphs, shortRef, titleCase, type Section } from "../lib/api";

/** One section as printed in the gazette: margin note beside numbered subsections. */
export default function Statute({ initial, focus, onOpen, onClose }: { initial: Section; focus: boolean; onOpen: (id: string) => void; onClose: () => void }) {
  const [full, setFull] = useState<Section | null>(null);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  // remounted per section (key=id), so state starts fresh
  const sec: Section = full ? { ...initial, ...full, via: initial.via, partial: false } : initial;

  useEffect(() => {
    if (focus) heading.current?.focus(); // not when opened automatically beside a new answer
    // the answer carries only the excerpt it used; fetch the whole section
    let live = true;
    getSection(initial.id).then((f) => live && setFull(f)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [initial.id]); // eslint-disable-line react-hooks/exhaustive-deps -- focus only matters on mount

  const pages = sec.source_pages;
  return (
    <article className="statute" aria-labelledby="statute-title">
      <header className="statute-head">
        <nav aria-label="Where this section sits" className="crumbs">
          <span>{actOf(sec.id)}</span>
          {sec.chapter && <span>{/schedule/i.test(sec.chapter) ? sec.chapter : `Chapter ${sec.chapter}`}{sec.chapter_title && !/schedule/i.test(sec.chapter) ? `, ${titleCase(sec.chapter_title)}` : ""}</span>}
          {sec.part && <span>Part {sec.part}</span>}
        </nav>
        <button className="close" onClick={onClose} aria-label="Close section">Close</button>
      </header>

      <h2 id="statute-title" ref={heading} tabIndex={-1}>
        <span className="act">{sec.act}</span>
        {longRef(sec)}{sec.title ? `: ${titleCase(sec.title)}` : ""}
      </h2>
      <p className="version">{sec.version}</p>

      {sec.amended_by.length > 0 && (
        <p className="amended">
          This section was amended by the Business Facilitation Act 2022.{" "}
          {sec.amended_by.map((id) => (
            <button key={id} className="link" onClick={() => onOpen(id)}>Read the amendment ({actOf(id)}, {id.split(":")[1].replace(/^sch(\d+)-p(\d+)$/, "Sch $1, Pt $2")})</button>
          ))}
        </p>
      )}
      {sec.via === "cross_ref" && <p className="via">Included because a retrieved section refers to it.</p>}

      <div className="gazette">
        <p className="margin-note" aria-hidden="true">{sec.title && titleCase(sec.title)}</p>
        <div className="body">
          {paragraphs(sec.text).map((p, i) => (
            <p key={i} className={`l${p.level}`}>
              {p.marker && <span className="mk">{p.marker}</span>}
              {p.text}
            </p>
          ))}
          {sec.partial && !error && <p className="loading">Loading the rest of the section…</p>}
        </div>
      </div>
      {error && <p className="error" role="alert">Showing the excerpt only. {error}</p>}

      {pages.length > 0 && (
        <p className="pages">Printed on page{pages.length > 1 ? "s" : ""} {pages.length > 1 ? `${pages[0]}–${pages[pages.length - 1]}` : pages[0]} of the source PDF</p>
      )}
    </article>
  );
}

/** "s 35" -> "Section 35", "Sch 2, Pt 1" -> "Second Schedule, Part 1" style long form */
const longRef = (s: Section) => shortRef(s).replace(/^s /, "Section ").replace(/^Sch /, "Schedule ").replace(/, Pt /, ", Part ");
