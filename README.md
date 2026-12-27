# PolicyPal

Ask questions about your insurance policy and check every answer on the page it came from.

## Features
- React frontend, FastAPI backend, PostgreSQL + pgvector (SQLite for quick local use)
- Hybrid search (keyword + embeddings) merged with Reciprocal Rank Fusion, optional cross-encoder reranker
- Citations verified in code, with the quoted line highlighted on the source page
- Claim checklist agent (LangGraph); waiting periods and deadlines calculated in Python
- Compare two policies on the same question
- Answers in English, Hindi or Marathi, voice input and read aloud (browser support varies)
- Scanned pages (OCR) and table extraction, background upload processing
- Accounts, per-user access control, upload and rate limits, full delete
- Admin dashboard with usage and evaluation results
- Evaluation script, tests on SQLite and PostgreSQL, Docker Compose, GitHub Actions

## Architecture
```
PDF -> text / OCR / tables -> clause-aware chunks -> embeddings -> PostgreSQL (tsvector + pgvector)
Question -> rewrite -> keyword + vector search -> RRF -> (rerank) -> LLM -> verify citations
Claim -> LangGraph: gather passages -> extract facts -> calculate dates
```

## Setup
1. `cp .env.example .env` (Windows: `copy .env.example .env`)
2. In `.env`, set `GEMINI_API_KEY` (free from Google AI Studio) and `ADMIN_EMAIL` (your login email).
   Never commit `.env`; it is already in `.gitignore`.

### Option A: Docker (full stack with PostgreSQL)
```bash
docker compose up --build
```

### Option B: Python only (SQLite)
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.check_setup      # tests your key and model names
python -m scripts.make_sample_policy
uvicorn app.main:app --reload
```
Open http://localhost:8000, create an account and upload `sample_policy.pdf`.

To change the frontend (needs Node 20.19+ or 22.12+): `cd frontend && npm install && npm run dev`,
then `npm run build`.

Optional reranker: `pip install -r requirements-rerank.txt` and set `USE_RERANKER=1`.

## Test and evaluate
```bash
python -m pytest -q
python -m eval.run_eval
python -m eval.run_eval --pdf my_policy.pdf --questions my_questions.json
```

## Results
Run the evaluation with your API key and paste the table here. State the number of
questions and policies used.

## Design choices
- **PostgreSQL + pgvector:** users, chunks, keyword index and vectors in one database.
  SQLite keeps local development simple.
- **RAG instead of fine-tuning:** every user's policy is different and answers need a source.
- **Date maths in code:** language models are unreliable at calculation.

## Limitations
- A verified quote shows the text exists, not that the answer interpreted it correctly.
- Background processing and rate limits live in one server process; use a job queue and Redis to scale.
- Vector search scans one policy's chunks, which is fast at this size; large corpora need an HNSW index.
- Gemini's free tier may use your data to improve Google products: use sample or public policies.
- This tool explains a document. It does not promise that a claim will be approved.
