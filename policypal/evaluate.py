"""Usage: python evaluate.py DOC_ID questions.csv
CSV columns: question,expected_page  (leave the page empty if the policy has no answer)."""
import csv, sys, time
from app import REFUSAL, answer, retrieve

doc = int(sys.argv[1])
hits = found = refused = missing = 0
for row in csv.DictReader(open(sys.argv[2], encoding="utf-8")):
    q, page = row["question"], row["expected_page"].strip()
    if page:
        found += 1
        hits += int(page) in [p for _, p, _ in retrieve(doc, q)]
    else:
        missing += 1
        refused += REFUSAL in answer(doc, q)["answer"]
    time.sleep(5)  # stay under free-tier rate limits
if found: print(f"Retrieval hit@4: {hits}/{found}")
if missing: print(f"Correct refusals: {refused}/{missing}")
