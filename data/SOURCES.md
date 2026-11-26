# Sources

One row per act. PDFs are not committed (see `.gitignore`); re-download from the URL and check the SHA-256.
Record amendments found later in "Known amendments" and flag affected eval questions.

| act_id | Act | Version used | Source (host) | Downloaded | Pages | File |
|---|---|---|---|---|---|---|
| constitution-1999 | Constitution of the Federal Republic of Nigeria 1999 (as amended) | Consolidated text with 1st–3rd Alterations (2010), 4th (2017) and 5th (2023) | [PLAC](https://placng.org/i/wp-content/uploads/2023/11/Constitution-of-the-Federal-Republic-of-Nigeria-1999-Updated.pdf) (civil-society compilation, not the gazette) | 2026-11-13 | 280 | data/raw/constitution-1999.pdf |
| ndpa-2023 | Nigeria Data Protection Act 2023 | Act No. 37, Official Gazette No. 119, Vol. 110, 1 July 2023 | [NDPC](https://ndpc.gov.ng/wp-content/uploads/2024/03/Nigeria_Data_Protection_Act_2023.pdf) (regulator, gazette copy) | 2026-11-13 | 43 | data/raw/ndpa-2023.pdf |
| labour-act | Labour Act, Cap. L1, Laws of the Federation of Nigeria 2004 | LFN 2004 revised edition | [PLAC Laws of Nigeria](https://lawsofnigeria.placng.org/laws/L1.pdf) (scan with OCR text layer) | 2026-11-13 | 80 | data/raw/labour-act.pdf |
| electoral-act-2026 | Electoral Act 2026 | Act No. 1 of 2026, Official Gazette No. 40, Vol. 113, 2 March 2026 | [National Assembly](https://nass.gov.ng/documents/download/11248) (gazette copy) | 2026-11-13 | 121 | data/raw/electoral-act-2026.pdf |
| cama-2020 | Companies and Allied Matters Act 2020 | Act No. 3, Official Gazette No. 124, Vol. 107, 10 August 2020 | [hacdn.io mirror](https://oo.hacdn.io/media/documents/Nigeria_-_Companies_and_Allied_Matters_Act_2020.pdf) (gazette scan, third-party host) | 2026-11-13 | 528 | data/raw/cama-2020.pdf |
| bfa-2022 | Business Facilitation (Miscellaneous Provisions) Act 2022 (often called "2023") | Act No. 5 of 2022, Official Gazette No. 32, Vol. 110, 17 Feb 2023; commenced 8 Feb 2023 | [SABI Law](https://sabilaw.org/wp-content/uploads/2023/03/Business-Facilitation-Misc-Provisions-Act-2022-searchable-pdf-1.pdf) (gazette copy, third-party host) | 2026-11-13 | 27 | data/raw/bfa-2022.pdf |

## SHA-256

```
cc26045f80bd9dbf0e11a39332c512dce0e5a0659c4dafc486dfc0f731c559a8  constitution-1999.pdf
5bfb22cf7b344e92ecca9b80decf73db694a0d1000c4f42188f46e047d8df075  ndpa-2023.pdf
cc7a9a8835ca1decd02d79d318053e3eb6f09d535a5f29a9fd02d512b6056341  labour-act.pdf
dee5a37b62b920c9cfaf009b7dc1dcf5ccb5cbbeff807f5487eac868ce882fd6  electoral-act-2026.pdf
d39745af4eaeceb8dbdc3678bb5d072b48ad5e022ead3b1cec7f94b88b01a2c8  cama-2020.pdf
255ef1e178f52e8fa01339b1dafba5a92621d6f2c9d325d429a0da9da8b54a33  bfa-2022.pdf
```

## Known amendments and caveats

- **Constitution:** the Sixth Alteration Bill 2026 (state police) has passed the state assemblies and was awaiting presidential assent as of early Nov 2026. If it is signed, the affected sections (police, Chapter VI Part III and related lists) must be updated and eval questions flagged.
- **Constitution, First Schedule:** the PLAC text lists 18 LGAs for Yobe ("Karasuwa, Karawa, ..."), giving 769 in total against 768 in s3(6). Yobe has 17; "Karawa" looks like a stray duplicate of Karasuwa. The chunk text keeps it (verbatim rule). Check against the 1999 gazette if one turns up, and avoid eval questions that depend on Yobe's LGA count.
- **Electoral Act:** the Electoral Act 2022 (No. 13) was **repealed** by the Electoral Act 2026 (signed 18 Feb 2026). The corpus uses 2026.
- **CAMA 2020:** amended by the Business Facilitation Act (`bfa-2022`, Schedule Part I = chunk `bfa-2022:sch1-p1`, about 20 sections, e.g. ss. 78(3), 240, 283, 378(1)). The CAMA gazette text is **unamended**; the amendments live in `bfa-2022` as amending instructions ("section 78 is amended by..."). For questions on those sections, both the CAMA section and the BFA section are gold. The parser links them: the 20 amended CAMA sections carry `bfa-2022:sch1-p1` in `cross_refs`, and each BFA piece lists the CAMA sections it amends. The BFA also amends 20 other acts outside the corpus (Schedule Parts II–XXI, chunks `sch1-p2`…`sch1-p21`); those parts stay in as-is.
- **Labour Act:** no enacted amendment found (amendment bills pending as of 2025–26). The text layer comes from OCR and has errors (e.g. "tenns" for "terms", "Ll" for "L1"). Compare `text` fields against the page image, not just the extracted text. Corrections are applied at parse time from `data/ocr-fixes/labour-act.tsv` (each pair checked against the scan); see `docs/spotcheck-labour.md`. Only the Act (pp 4–55) is parsed; the subsidiary legislation bound after it (Labour Regulations, Dock Labour Rules) is not in the corpus.
- **Rejected copies:** the INEC Electoral Act 2022 link returns 404. The ICNL "CAMA 2020" PDF is the 2019 bill text, not the gazetted Act.
