"""Preview the saved classifier on the demo profiles without sending alerts."""

import argparse
import json

from app import database, reranker
from app.ml.inference import MODEL, guarded_selection, predict, select
from app.ml.precision_features import OUTPUT, COLUMNS, augment
from app.ml.relevance_features import FEATURES, features
from scripts.evaluate import isolated


def preview(author, text, precision=False):
    path = OUTPUT if precision else MODEL
    model = json.loads(path.read_text(encoding="utf8"))
    with isolated():
        with database.connect() as db:
            agent = db.execute("SELECT id FROM agents WHERE name_key = %s", (author.casefold(),)).fetchone()
        if not agent:
            raise ValueError("Choose a publisher from app/agents.json")
        rows = features(text, agent["id"])
    columns = FEATURES
    if precision and model["features"] == COLUMNS:
        rows = augment(text, author, rows)
        columns = COLUMNS
    scores = [predict(model, r["values"], columns) for r in rows]
    selected = select(rows, scores, model["cutoff"])
    fallback = None
    if precision:
        old = json.loads(MODEL.read_text(encoding="utf8"))
        previous = select(rows, [predict(old, r["values"][:len(FEATURES)]) for r in rows], old["cutoff"])
        selected, fallback = guarded_selection(text, rows, scores, model["cutoff"], previous)
    return {"classifier": model["kind"], "cutoff": model["cutoff"],
            "withdrawn": reranker.withdrawn(text), "selected": selected, "fallback": fallback,
            "scores": {r["name"]: round(s, 5) for r, s in zip(rows, scores)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("author")
    parser.add_argument("text")
    parser.add_argument("--precision", action="store_true", help="Use the Phase 12 model")
    args = parser.parse_args()
    print(json.dumps(preview(args.author, args.text, args.precision), indent=2))
