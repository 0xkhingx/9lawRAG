export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Section = {
  id: string;
  act_id: string;
  act: string;
  section: string;
  title: string | null;
  chapter: string | null;
  chapter_title: string | null;
  part: string | null;
  version: string;
  amended_by: string[];
  text: string;
  source_pages: number[];
  via?: string | null;
  partial?: boolean;
};

export type Answer = {
  question: string;
  refused: boolean;
  answer: string;
  citations: string[];
  sections: Section[];
  disclaimer: string;
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API + path, init);
  } catch {
    throw new Error(`Can't reach the answer service at ${API}. Start it with: uvicorn api.main:app`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg;
    throw new Error(detail ?? `The answer service returned an error (${res.status}).`);
  }
  return res.json();
}

export const ask = (question: string) =>
  call<Answer>("/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }) });

export const getSection = (id: string) => call<Section>(`/sections/${encodeURIComponent(id)}`);

/** "constitution-1999:s35" -> "s 35"; "...:sch2-p1" -> "Sch 2, Pt 1" */
export function shortRef(s: Pick<Section, "section" | "id">) {
  const sch = /^sch(\d+)(?:-p(\d+))?$/.exec(s.section);
  if (sch) return `Sch ${sch[1]}${sch[2] ? `, Pt ${sch[2]}` : ""}`;
  return s.section === "preamble" ? "Preamble" : `s ${s.section}`;
}

export const SHORT_ACT: Record<string, string> = {
  "constitution-1999": "Constitution",
  "cama-2020": "CAMA 2020",
  "bfa-2022": "BFA 2022",
  "electoral-act-2026": "Electoral Act 2026",
  "labour-act": "Labour Act",
  "ndpa-2023": "NDPA 2023",
};
export const actOf = (id: string) => SHORT_ACT[id.split(":")[0]] ?? id.split(":")[0];

/** Some gazettes print headings in capitals; show them in sentence case (display only). */
export const titleCase = (s: string) => (s === s.toUpperCase() ? s.toLowerCase().replace(/^\w/, (c) => c.toUpperCase()) : s);

export type Para = { marker: string | null; level: number; text: string };

/** Statute text -> paragraphs with subsection level: (1) = 1, (a) = 2, (ii) = 3. Joins hard-wrapped lines. */
export function paragraphs(text: string): Para[] {
  const out: Para[] = [];
  let lastLetter = "";
  for (const line of text.split("\n")) {
    const m = /^\((\d+[A-Z]*|[a-z]{1,4})\)\s*(.*)$/.exec(line.trim());
    if (!m) {
      if (out.length) out[out.length - 1].text += " " + line.trim();
      else out.push({ marker: null, level: 0, text: line.trim() });
      continue;
    }
    const mk = m[1];
    // "(i)" after "(h)" is a letter; otherwise i/v/x runs are roman sub-paragraphs
    const roman = /^[ivx]+$/.test(mk) && !(mk === "i" && lastLetter === "h") && !(mk === "v" && lastLetter === "u") && !(mk === "x" && lastLetter === "w");
    const level = /^\d/.test(mk) ? 1 : roman ? 3 : 2;
    if (level === 2) lastLetter = mk;
    out.push({ marker: `(${mk})`, level, text: m[2] });
  }
  // a section without numbered subsections starts its (a), (b) at the first indent
  if (!out.some((p) => p.level === 1)) for (const p of out) if (p.level > 1) p.level -= 1;
  return out.filter((p) => p.text || p.marker);
}
