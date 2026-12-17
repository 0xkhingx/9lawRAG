# 9lawRAG web

The question page for 9lawRAG. It calls the FastAPI service in `../api`. Every cited section opens beside the answer in the layout of a printed gazette: the margin note on the left, numbered subsections, the act's version and any amendment, and the page numbers in the source PDF.

## Run locally

```bash
# 1. API, from the repo root (loads the embedding model; the first run embeds the corpus unless the .npy cache is present)
uvicorn api.main:app --port 8000

# 2. this app
cd web && npm install && npm run dev      # http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL` if the API isn't at `http://localhost:8000`. The API only accepts browser requests from the origins listed in `NINELAW_CORS` (default `http://localhost:3000`).

## Design notes

- The page uses two typefaces with separate jobs. Public Sans is for the question and the answer, which are spoken explanation. Spectral is only for statute text, so the law looks printed.
- Features taken from reference apps:
  - From Perplexity: inline citation chips with a hover preview.
  - From AI workspace chats: sources kept next to the answer.
  - From legislation.gov.uk: the breadcrumb, a version line, amendment notices and hanging-indent subsections.
- A refusal says which acts are covered and still lists the closest sections, so people can check for themselves.
- The disclaimer ("legal information, not legal advice") appears with every answer and refusal. Don't remove it (see `../CLAUDE.md`).
