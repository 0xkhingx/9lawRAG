"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import Statute from "./components/Statute";
import { ask, actOf, shortRef, titleCase, type Answer, type Section } from "./lib/api";

const EXAMPLES = [
  "How long can police hold someone before taking them to court?",
  "Wetin be the minimum age to contest for president?",
  "Can my employer collect my data without telling me?",
  "How many days of annual leave am I entitled to?",
];

const CITE = /\[([a-z0-9-]+:[^\]\s]+)\]/g;

export default function Home() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpenState] = useState<Section | null>(null);
  const [userOpened, setUserOpened] = useState(false);
  const setOpen = (s: Section | null, byUser = true) => { setOpenState(s); setUserOpened(byUser); };

  async function submit(question: string, e?: FormEvent) {
    e?.preventDefault();
    if (question.trim().length < 3) return setError("Type a question of at least a few words.");
    setBusy(true);
    setError("");
    setOpen(null);
    try {
      const r = await ask(question);
      setRes(r);
      if (!r.refused && r.sections[0] && window.matchMedia("(min-width: 64rem)").matches) setOpen(r.sections[0], false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const close = (id: string) => {
    setOpen(null);
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-id="${id}"]`)?.focus());
  };

  const byId = new Map(res?.sections.map((s) => [s.id, s]));
  const openId = (id: string) => setOpen(byId.get(id) ?? ({ id, section: id.split(":")[1].replace(/^s/, ""), act: actOf(id), title: null, text: "", source_pages: [], amended_by: [], version: "", act_id: id.split(":")[0], chapter: null, chapter_title: null, part: null, partial: true } as Section));

  return (
    <div className={`shell${open ? " has-panel" : ""}`}>
      <main className="ask">
        <header className="masthead">
          <h1>Ask the law</h1>
          <p>
            Answers from the text of Nigerian legislation, with every point linked to the section it comes from:
            the 1999 Constitution, CAMA 2020, the Business Facilitation Act 2022, the Electoral Act 2026, the
            Labour Act and the Nigeria Data Protection Act 2023.
          </p>
        </header>

        <form className="question" onSubmit={(e) => submit(q, e)}>
          <label htmlFor="q">Your question, in English or Pidgin</label>
          <div className="row">
            <textarea id="q" value={q} rows={2} maxLength={500} placeholder="e.g. Can police arrest me without a warrant?"
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(q); } }} />
            <button type="submit" disabled={busy}>{busy ? "Searching…" : "Ask"}</button>
          </div>
        </form>

        {error && <p className="error" role="alert">{error}</p>}

        <div aria-live="polite" aria-busy={busy}>
          {!res && !busy && (
            <section className="examples" aria-label="Example questions">
              <p>Try one of these:</p>
              <ul>
                {EXAMPLES.map((x) => (
                  <li key={x}><button type="button" className="link" onClick={() => { setQ(x); submit(x); }}>{x}</button></li>
                ))}
              </ul>
            </section>
          )}

          {res && !busy && (
            <section className="result">
              <p className="asked">{res.question}</p>
              {res.refused ? (
                <>
                  <p className="refusal">{res.answer}</p>
                  {res.sections.length > 0 && <p className="near">These were the closest sections, but they don&apos;t answer the question:</p>}
                </>
              ) : (
                <p className="answer">{withCites(res.answer, byId, openId, open?.id)}</p>
              )}

              {res.sections.length > 0 && (
                <ul className="sources">
                  {res.sections.map((s) => (
                    <li key={s.id}>
                      <button data-id={s.id} className={`source${open?.id === s.id ? " on" : ""}`} onClick={() => setOpen(s)} aria-pressed={open?.id === s.id}>
                        <span className="ref">{actOf(s.id)}, {shortRef(s)}</span>
                        <span className="t">{s.title && titleCase(s.title)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <p className="disclaimer">{res.disclaimer}</p>
            </section>
          )}
        </div>
      </main>

      {open && (
        <aside className="panel" aria-label="Section text" onKeyDown={(e) => e.key === "Escape" && close(open.id)}>
          <Statute key={open.id} initial={open} focus={userOpened} onOpen={openId} onClose={() => close(open.id)} />
        </aside>
      )}
    </div>
  );
}

/** Replace [act:sNN] markers with chips that open the section, with a hover preview. */
function withCites(text: string, byId: Map<string, Section>, openId: (id: string) => void, current?: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(CITE)) {
    out.push(text.slice(last, m.index));
    const id = m[1];
    const s = byId.get(id);
    out.push(
      <span key={m.index} className="cite-wrap">
        <button type="button" className={`cite${current === id ? " on" : ""}`} onClick={() => openId(id)} aria-describedby={`pv-${m.index}`}>
          {actOf(id)} {s ? shortRef(s) : id.split(":")[1]}
        </button>
        {s && (
          <span role="tooltip" id={`pv-${m.index}`} className="preview">
            <strong>{s.title && titleCase(s.title)}</strong>
            {s.text.slice(0, 160)}…
          </span>
        )}
      </span>,
    );
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}
