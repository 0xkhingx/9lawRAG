# CAMA 2020 spot-check (Phase 1)

20 random chunks (seed 13; CAMA is over half the corpus). Check section number, margin-note title, Part / Chapter, and text boundaries.

Automated checks done: all 6,653 paragraphs verbatim on their cited pages, with running headers stripped so paragraphs can cross a page break (one miss: a column of the blank annual-return form in the Seventh Schedule); every body line of pp 33–526 lands in a chunk, except section/Part/Chapter/cross-headings (kept as metadata), the "Section N" notes under each schedule heading (kept as `cross_refs`) and the 10pt column headers of the blank annual-return forms in the Seventh to Ninth Schedules (pp 507–517), which are the same size as margin notes; all 870 titles compared with the arrangement of sections.

Structure: Parts A–G (lettered) → `part`; numbered Chapters within each Part → `chapter` / `chapter_title` (Part A has none). Centred capitals cross-headings inside Chapters ("ISSUE OF SHARES") are headings, not text. 15 Schedules; where a schedule is divided into Parts, each Part is its own chunk (`sch1-p1` …) with the schedule's title in `chapter_title`; a bare "PART I" gets the title "Seventh Schedule, Part I".

Amendments: the 20 sections amended by the Business Facilitation Act 2022 link to `bfa-2022:sch1-p1` in `cross_refs`, and each BFA piece links back to the sections it amends. The CAMA text itself is the unamended 2020 gazette text.

Layout slips handled: s642's number sits at the margin, not indented; s5 and s6 margin notes are only 12.8pt apart (split where a note line is level with a section start); citations under titles ("First / Schedule.") are dropped; the Sixth Schedule title's second line is printed at 7.7pt.

Print kept as printed: margin notes that differ from the arrangement of sections (e.g. s66 "…as a public limited company" vs "private" in the arrangement; s5 "allowances" vs "allowance"); s727 "Restricted in this Schedule application of Act to unregistered companies"; Chapter titles that run into a cross-heading in both the body and the arrangement (Chapter 13 "… OPPRESSIVE CONDUCT ACTION BY OR AGAINST THE COMPANY", Chapter 18, Chapter 21).

| ✓ | id | piece | title | part / chapter | PDF pages | starts | ends |
|---|---|---|---|---|---|---|---|
| ☐ | `cama-2020:s27` | 1/2 | Requirements with respect to the memorandum of a company | B / 1 | 44, 45 | (1) The memorandum of association of eve… | …iciary in the memorandum of association. |
| ☐ | `cama-2020:s54` |  | Limitation of liability to contribute to share capital if memorandum, etc., altered | B / 1 | 57 | Except to the extent to which a member o… | …money by any other means to the company. |
| ☐ | `cama-2020:s129` |  | Power for unlimited company to provide reserve share capital on reregistration | B / 7 | 92 | If an unlimited company resolves to be r… | … purposes of the company being wound up. |
| ☐ | `cama-2020:s155` |  | Prohibition of payments of commissions, discounts out of shares and capital | B / 8 | 102 | (1) Except as provided in section 156, n… | …ould have been legal under this section. |
| ☐ | `cama-2020:s222` | 2/6 | Registration of charges created by companies | B / 9 | 135, 136, 137, 138 | (3) Where a charge affects or relates to… | …y are to be delivered to the Commission. |
| ☐ | `cama-2020:s226` |  | Existing charges | B / 9 | 140 | (1) Where, at the date of commencement o… | …s not affect the validity of the charge. |
| ☐ | `cama-2020:s254` | 3/3 | Proxies | B / 10 | 153, 154 | (7) The instrument appointing a proxy an… | …lies to general meetings of the company. |
| ☐ | `cama-2020:s255` |  | Corporation representation at meetings of companies, etc | B / 10 | 154 | (1) A corporation, whether a company wit… | …der of debentures of that other company. |
| ☐ | `cama-2020:s319` |  | Particulars of directors to be registered | B / 11 | 186 | (1) A company’s register of directors sh… | …d to be the company’s registered office. |
| ☐ | `cama-2020:s322` |  | Power to make regulations on particulars of directors | B / 11 | 187 | The Minister may by regulations, vary pa… | … directors and to notify the Commission. |
| ☐ | `cama-2020:s373` |  | Savings for legal practitioners and bankers | B / 13 | 209 | Nothing in this Part requires disclosure… | … their customers other than the company. |
| ☐ | `cama-2020:s393` |  | Entitlement to deliver financial statements in modified form | B / 14 | 222 | (1) In certain cases a company’s directo… | …eliver” means deliver to the Commission. |
| ☐ | `cama-2020:s402` |  | Exemption from audit requirement | B / 15 | 229 | (1) A company is exempt from the require… | … as may be prescribed by the Commission. |
| ☐ | `cama-2020:s452` |  | Power to appoint by holder of floating charge | B / 18 | 252, 253 | (1) Subject to section 450 of this Act, … | …ment by the holder of a floating charge. |
| ☐ | `cama-2020:s459` |  | Power to appoint by company or directors | B / 18 | 255 | (1) A company may appoint an administrat… | …o appoint an administrator out of Court. |
| ☐ | `cama-2020:s486` |  | Administrator’s proposals | B / 18 | 265, 266 | (1) The administrator of a company shall… | …accordance with section 546 of this Act. |
| ☐ | `cama-2020:s516` |  | Form and extent of consent | B / 18 | 276 | (1) Consent, for the purposes of section… | … with subsection (3) commits an offence. |
| ☐ | `cama-2020:s523` |  | Discharge of administration order on cessation of administration | B / 18 | 280 | (1) This section applies where— (a) the … | …hall discharge the administration order. |
| ☐ | `cama-2020:s757` |  | Name | C / 2 | 385 | (1) Every limited liability partnership … | …y corporate, or a registered trade mark. |
| ☐ | `cama-2020:sch6-p1` | 3/3 | MODIFIED FINANCIAL STATEMENTS INTRODUCTORY | I | 501, 502 | (3) If the directors propose to rely on … | …mpany’s accounts in respect of the year. |
