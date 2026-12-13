"""Preview the saved classifier on the demo profiles without sending alerts."""

import argparse
import json
from math import exp
import re
from struct import pack, unpack

from app import database, reranker
from evaluate import isolated
from relevance_features import FEATURES, ROOT, features

MODEL = ROOT / "benchmarks" / "classifier.json"


def predict(model, values, columns=FEATURES):
    # The model file is plain data. No pickle or training library is needed.
    if model["features"] != columns or len(values) != len(columns):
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


def guarded_selection(text, rows, scores, cutoff, previous):
    """Protect the earlier model's first choice on explicit requests."""
    from precision_features import CLOSED, REQUEST

    selected = select(rows, scores, cutoff)
    request = REQUEST.search(text) or re.search(r"\b(joint|invitation|collaborat\w*)\b", text, re.I)
    if (previous and request and not CLOSED.search(text)
            and previous[0] not in selected and len(selected) < 5):
        return selected + [previous[0]], previous[0]
    return selected, None


def preview(author, text, precision=False):
    from precision_features import OUTPUT, COLUMNS, augment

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
