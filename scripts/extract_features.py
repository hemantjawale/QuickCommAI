"""Create labelled training inputs using only the isolated demo directory."""

from app import database, reranker
from app.ml.relevance_features import features
from scripts.evaluate import isolated
from scripts.evaluate_relevance import typo


def extract(rows):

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
