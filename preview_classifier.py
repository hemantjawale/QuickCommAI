"""Preview the saved classifier on the demo profiles without sending alerts."""

import argparse
import json
from math import exp
from struct import pack, unpack

from app import database, reranker
from evaluate import isolated
from relevance_features import FEATURES, ROOT, features

MODEL = ROOT / "benchmarks" / "classifier.json"


def predict(model, values):
    # The model file is plain data. No pickle or training library is needed.
    if model["features"] != FEATURES or len(values) != len(FEATURES):
        raise ValueError("Feature schema changed. Retrain the classifier.")
    if model["kind"] == "logistic":
        z = model["bias"] + sum(x * w for x, w in zip(values, model["weights"]))
        return 1 / (1 + exp(-max(-700, z)))

    if model["kind"] not in ("tree", "forest"):
        raise ValueError("Unknown classifier")
    # scikit-learn compares single precision inputs to double precision splits.
    x = [unpack("f", pack("f", v))[0] for v in values]
    scores = []
    for tree in model["trees"]:
        node = tree[0]
        while isinstance(node, list):
            column, threshold, left, right = node
            node = tree[left if x[column] <= threshold else right]
        scores.append(node)
    return sum(scores) / len(scores)


def select(candidates, scores, cutoff):
    pairs = sorted(zip(candidates, scores, strict=True), key=lambda p: -p[1])
    return [row["name"] for row, score in pairs if score >= cutoff][:5]


def preview(author, text):
    model = json.loads(MODEL.read_text(encoding="utf8"))
    with isolated():
        with database.connect() as db:
            agent = db.execute("SELECT id FROM agents WHERE name_key = %s", (author.casefold(),)).fetchone()
        if not agent:
            raise ValueError("Choose a publisher from app/agents.json")
        rows = features(text, agent["id"])
    scores = [predict(model, r["values"]) for r in rows]
    return {"classifier": model["kind"], "cutoff": model["cutoff"],
            "withdrawn": reranker.withdrawn(text), "selected": select(rows, scores, model["cutoff"]),
            "scores": {r["name"]: round(s, 5) for r, s in zip(rows, scores)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("author")
    parser.add_argument("text")
    args = parser.parse_args()
    print(json.dumps(preview(args.author, args.text), indent=2))
