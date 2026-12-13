"""Convert a post into numeric evidence for each potential recipient."""

from math import log
from pathlib import Path

from app import database, reranker
from app.models import Rerank, Search

ROOT = Path(__file__).resolve().parent
FEATURES = ["similarity", "shared_words", "business_bonus", "log_direct",
            "log_blended", "similarity_gap", "log_direct_gap"]


def features(text, author):
    # The same withdrawal rule applies to the live router and the experiment.
    if reranker.withdrawn(text):
        return []
    query = Rerank(text=text, author_agent_id=author, use_feedback=False)
    candidates = database.hybrid_search(
        Search(text=text, author_agent_id=author, limit=50), include_profiles=True)
    scored = reranker.score_candidates(query, candidates, {})
    if not scored:
        return []

    # Logs make very small scores easier to distinguish. A gap of zero means
    # this candidate leads its peers on that particular signal.
    best_similarity = max(r["similarity"] for r in scored)
    direct = [log(max(r["checks"]["original post"], 1e-12)) for r in scored]
    best_direct = max(direct)
    result = []
    for row, raw in zip(scored, direct, strict=True):
        values = [row["similarity"], len(row["shared_terms"]), row["business_bonus"],
                  raw, log(max(row["base_score"], 1e-12)),
                  row["similarity"] - best_similarity, raw - best_direct]
        result.append({"name": row["company_name"], "values": values, "baseline": row["base_score"]})
    return result


def extract(rows):
    from evaluate import isolated
    from evaluate_relevance import typo

    # Only the ten original profiles are present. No live feedback is read.
    with isolated():
        with database.connect() as db:
            agents = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}
        for n, row in enumerate(rows, 1):
            for variant, text in [("clean", row["text"]), ("typo", typo(row["text"]))]:
                candidates = features(text, agents[row["author"]])
                if len(candidates) != (0 if reranker.withdrawn(text) else 9):
                    raise ValueError(f"Unexpected candidate count for {row['id']}")
                yield {"id": row["id"], "variant": variant, "candidates": candidates}
            if n % 25 == 0:
                print(f"Extracted features for {n} posts and their typo variants", flush=True)
