# PolicyPal
Retrieval-augmented Q&A over insurance policy PDFs: FastAPI, Gemini, SQLite, NumPy cosine search, JWT.

## Run
    python -m venv venv
    source venv/bin/activate        # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env            # add your key from Google AI Studio
    uvicorn app:app --reload        # open http://127.0.0.1:8000

## Features
Chat with follow-ups and page citations, claim checklist, user and admin roles, rate limiting (10 per minute).

## Test and evaluate
    python -m pytest
    python evaluate.py 1 questions.csv   # replace the sample rows with 30 questions from your PDF

## How it works
PDF -> page text -> 900-character chunks (150 overlap) -> embeddings -> SQLite.
Question -> embedding -> top 4 chunks by cosine similarity -> Gemini answers with page citations.

## Limits
No OCR for scanned PDFs, brute-force search, in-memory rate limiting only. Use public policy documents only:
text is sent to Google, and free-tier data may be used to improve their products.
