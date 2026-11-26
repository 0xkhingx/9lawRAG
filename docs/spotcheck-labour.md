# Labour Act spot-check (Phase 1)

12 random chunks (seed 13). Check section number, title, part, text boundaries, **and the wording against the page image** (the text layer is OCR).

Scope: the Act only (PDF pp 4–55: sections 1–92 and the Schedule). The Labour Regulations, Dock Labour (Registration and Control of Employment) Rules and their Application Declaration (pp 55–80, subsidiary legislation) are not parsed.

Automated checks done: all 2,331 body lines of pp 4–54 land in a chunk (only section headings, Part/group headings and LFN amendment notes such as "[1989 No. 25.]" are left out); all 92 titles compared with the arrangement of sections.

OCR corrections: 120+ reviewed pairs in `data/ocr-fixes/labour-act.tsv` (e.g. "tbe"→"the", "!bat"→"that", "Sociallnsnrance"→"Social Insurance"), plus generic rules in `parsing.py` ("(I)"→"(1)" for labels and "subsection (I)" references, "word~ word" line-break joins). Every fine amount and every garbled paragraph label was read off a rendered crop of the scan. Naira is printed as the barred-N sign; written "N" to match the other acts.

Print kept as printed: s70's heading reads "Employment exchange" (the arrangement and Part III group heading say "exchanges").

Known limit: OCR slips that form a real word (e.g. "heating" for "hearing" in s85, caught) can only be found by reading against the page image, so the spot-check below compares wording, not just boundaries.

| ✓ | id | piece | title | part | PDF pages | starts | ends |
|---|---|---|---|---|---|---|---|
| ☐ | `labour-act:s16` |  | Sick leave | I | 12 | Subject to the Workmen's Compensation Ac… | … practitioner nominated by the employer. |
| ☐ | `labour-act:s20` |  | Redundancy | I | 13 | (1) In the event of redundancy- (a) the … | …loyment caused by an excess of manpower. |
| ☐ | `labour-act:s25` |  | Recruiter's licence | II | 16, 17 | (1) The Minister may licence fit and pro… | …all be published in the Federal Gazette. |
| ☐ | `labour-act:s28` |  | Health | II | 18, 19 | (1) Every recruited worker shall be medi… | … of any particular recruiting operation. |
| ☐ | `labour-act:s32` |  | Capitation fee | II | 20 | Upon the completion of any agreement for… | …ing operation, by the Minister by order. |
| ☐ | `labour-act:s71` |  | Fee-charging employment agencies | III | 40 | (1) No person shall establish or operate… | …mediaries between employers and workers. |
| ☐ | `labour-act:s72` | 2/2 | Offences | III | 40, 41 | (3) In any proceedings under this sectio… | …esident in the area, as the case may be. |
| ☐ | `labour-act:s74` | 1/2 | Labour required in emergencies and for communal obligations | III | 41, 42 | (1) The Minister may make regulations re… | …s agreed to the requiring of the labour. |
| ☐ | `labour-act:s83` | 2/2 | Procedure | IV | 47, 48 | (5) At the request of the complainant, a… | …lainant at the hearing of the complaint. |
| ☐ | `labour-act:s89` |  | Savings and exemptions | IV | 50 | (1) Nothing in this Act shall- (a) opera… | … Act or any specified provision thereof. |
| ☐ | `labour-act:s91` | 2/4 | Interpretation | IV | 51, 52, 53, 54 | "employer's permit" means an employer's … | …a declared under section 66 of this Act; |
| ☐ | `labour-act:s91` | 4/4 | Interpretation | IV | 51, 52, 53, 54 | "worker" means any person who has entere… | …Part or section so numbered in this Act. |
