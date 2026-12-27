"""Measures retrieval (recall@k, MRR) for each search mode, and answer quality.

Run:  python -m eval.run_eval            (retrieval + answers)
      python -m eval.run_eval --no-answers   (retrieval only, fewer API calls)
"""
import argparse
import json
import tempfile
import time
from pathlib import Path

from app import config, db, ingest, llm, rag, retrieval
from scripts.make_sample_policy import build


def main(args) -> None:
    questions = json.loads(Path(args.questions).read_text())
    answerable = [q for q in questions if q["page"]]
    report = {"mode": llm.embedder_name(), "questions": len(questions), "retrieval": {}}
    real_db, real_url = config.DB_PATH, config.DATABASE_URL
    with tempfile.TemporaryDirectory() as tmp:
        config.DB_PATH, config.DATABASE_URL = Path(tmp) / "eval.db", ""  # never touches real data
        db.init()
        with db.connect() as con:
            con.execute("INSERT INTO users(id, email, password_hash) VALUES (1,'eval@x.y','-')")
        pdf = args.pdf or str(build(Path(tmp) / "sample.pdf"))
        policy = ingest.create(1, "eval.pdf", pdf)
        ingest.process(policy, pdf)

        print(f"{'mode':10} recall@3   MRR   ({len(answerable)} questions)")
        for mode in ("vector", "keyword", "hybrid"):
            hits, reciprocal = 0, 0.0
            for item in answerable:
                found = retrieval.search(policy, item["q"], top_k=10, mode=mode)
                ranks = [i for i, c in enumerate(found, 1)
                         if c["page"] == item["page"] and item["contains"].lower() in c["text"].lower()]
                hits += bool(ranks and ranks[0] <= 3)
                reciprocal += 1 / ranks[0] if ranks else 0
            recall, mrr = hits / len(answerable), reciprocal / len(answerable)
            report["retrieval"][mode] = {"recall_at_3": round(recall, 3), "mrr": round(mrr, 3)}
            print(f"{mode:10} {recall:8.0%} {mrr:6.2f}")

        if not args.no_answers:
            correct = cited = refused = 0
            seconds = []
            for item in questions:
                started = time.time()
                result = rag.answer(policy, item["q"])
                seconds.append(time.time() - started)
                if item["page"]:
                    text = result["answer"] + " ".join(c["quote"] for c in result["citations"])
                    correct += item["contains"].lower() in text.lower()
                    cited += any(c["page"] == item["page"] for c in result["citations"])
                else:
                    refused += result["status"] == "not_found"
            report["answers"] = {
                "accuracy": f"{correct}/{len(answerable)}",
                "citation_accuracy": f"{cited}/{len(answerable)}",
                "correct_refusals": f"{refused}/{len(questions) - len(answerable)}",
                "avg_latency_s": round(sum(seconds) / len(seconds), 2)}
            print(json.dumps(report["answers"], indent=2))
    config.DB_PATH, config.DATABASE_URL = real_db, real_url
    (config.DATA_DIR / "eval_results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", help="your own policy PDF")
    parser.add_argument("--questions", default=str(Path(__file__).parent / "questions.json"))
    parser.add_argument("--no-answers", action="store_true")
    main(parser.parse_args())
