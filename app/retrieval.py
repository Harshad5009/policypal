"""Hybrid search: BM25 keywords + vector similarity, merged with Reciprocal Rank Fusion."""
from functools import lru_cache

import numpy as np

from . import config, db, llm


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def keyword_search(con, policy_id: int, query: str, limit: int) -> list[int]:
    terms = llm.words(query)
    if not terms:
        return []
    if db.is_postgres():
        tsquery = " | ".join(terms)  # terms are letters and digits only
        rows = con.execute(
            "SELECT id FROM chunks WHERE policy_id = ? AND tsv @@ to_tsquery('english', ?) "
            "ORDER BY ts_rank_cd(tsv, to_tsquery('english', ?)) DESC, id LIMIT ?",
            (policy_id, tsquery, tsquery, limit)).fetchall()
        return [r["id"] for r in rows]
    match = " OR ".join(f'"{t}"' for t in terms)  # quoted, so user text cannot break the query
    rows = con.execute(
        "SELECT c.id FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid "
        "WHERE chunks_fts MATCH ? AND c.policy_id = ? ORDER BY bm25(chunks_fts) LIMIT ?",
        (match, policy_id, limit)).fetchall()
    return [r["id"] for r in rows]


def vector_search(con, policy_id: int, rows, query: str, limit: int) -> list[int]:
    wanted = llm.embed([query], task="RETRIEVAL_QUERY")[0]
    if db.is_postgres():  # pgvector: cosine distance inside the database
        found = con.execute(
            "SELECT id FROM chunks WHERE policy_id = ? ORDER BY embedding <=> ?::vector, id LIMIT ?",
            (policy_id, db.vector(wanted), limit)).fetchall()
        return [r["id"] for r in found]
    matrix = np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
    return [rows[i]["id"] for i in np.argsort(-(matrix @ wanted), kind="stable")[:limit]]


@lru_cache(maxsize=1)
def _reranker():
    from sentence_transformers import CrossEncoder  # optional dependency
    return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")


def search(policy_id: int, query: str, top_k: int = 5, mode: str = "hybrid") -> list[dict]:
    with db.connect() as con:
        columns = "id, page, section, text" + ("" if db.is_postgres() else ", embedding")
        rows = con.execute(
            f"SELECT {columns} FROM chunks WHERE policy_id=? ORDER BY id",
            (policy_id,)).fetchall()
        if not rows:
            return []
        rankings = []
        if mode in ("hybrid", "vector"):
            rankings.append(vector_search(con, policy_id, rows, query, 20))
        if mode in ("hybrid", "keyword"):
            rankings.append(keyword_search(con, policy_id, query, 20))
    by_id = {r["id"]: r for r in rows}
    ids = rrf(rankings)
    if config.USE_RERANKER and ids:
        candidates = ids[:15]
        scores = _reranker().predict([(query, by_id[i]["text"]) for i in candidates])
        ids = [i for _, i in sorted(zip(scores, candidates), reverse=True)]
    return [{k: by_id[i][k] for k in ("id", "page", "section", "text")} for i in ids[:top_k]]
