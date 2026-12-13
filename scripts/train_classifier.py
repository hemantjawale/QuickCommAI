"""Fit relevance models, select on development posts and evaluate once on test."""

import csv
from hashlib import sha256
import json

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from scripts.evaluate_relevance import DATA, PROFILES, DEFAULT, CUTOFFS, load_cases, metrics
from app.ml.inference import MODEL, predict, select
from app.ml.relevance_features import FEATURES
from scripts.extract_features import extract

SEED = 42
GRID = [i / 100 for i in range(1, 100)]


def training_pairs(records):
    # Every post belongs to one split. Only training rows (including their
    # typos) become examples. The expected list supplies the target alone.
    x, y = [], []
    for record in records:
        if record["split"] != "train":
            continue
        for candidate in record["candidates"]:
            x.append(candidate["values"])
            y.append(int(candidate["name"] in record["expected"]))
    return x, y


def estimators():
    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        "tree": DecisionTreeClassifier(max_depth=5, min_samples_leaf=10, random_state=SEED),
        "forest": RandomForestClassifier(n_estimators=50, max_depth=6, min_samples_leaf=5,
                                         random_state=SEED, n_jobs=1),
    }


def export(kind, fitted, cutoff):
    model = {"kind": kind, "features": FEATURES, "cutoff": cutoff}
    if kind == "logistic":
        # Fold the fitted standardization into the weights for easy inference.
        scaler, classifier = fitted.steps[0][1], fitted.steps[1][1]
        weights = classifier.coef_[0] / scaler.scale_
        model["weights"] = weights.tolist()
        model["bias"] = float(classifier.intercept_[0] - weights @ scaler.mean_)
    else:
        model["trees"] = []
        for estimator in ([fitted] if kind == "tree" else fitted.estimators_):
            tree = estimator.tree_
            nodes = []
            for i in range(tree.node_count):
                if tree.children_left[i] == -1:
                    counts = tree.value[i, 0]
                    nodes.append(float(counts[1] / counts.sum()))
                else:
                    nodes.append([int(tree.feature[i]), float(tree.threshold[i]),
                                  int(tree.children_left[i]), int(tree.children_right[i])])
            model["trees"].append(nodes)
    return model


def add_scores(records, name, estimator):
    candidates = [c for r in records for c in r["candidates"]]
    scores = estimator.predict_proba([c["values"] for c in candidates])[:, 1]
    for c, score in zip(candidates, scores, strict=True):
        c[name] = float(score)


def chosen(row, name, cutoff):
    candidates = row["candidates"]
    return select(candidates, [c[name] for c in candidates], cutoff)


def evaluate(records, name, cutoff):
    return metrics([(r["expected"], chosen(r, name, cutoff)) for r in records])


def tune(records, name, grid):
    dev = [r for r in records if r["split"] == "dev" and r["variant"] == "clean"]
    if not dev:
        raise ValueError("Missing development data")
    # Break ties towards fewer false selections, then the stricter threshold.
    options = [(evaluate(dev, name, t), t) for t in grid]
    result, cutoff = max(options, key=lambda p: (p[0]["f1"] or 0, -p[0]["extra"], p[1]))
    return {"cutoff": cutoff, "dev": result}


def save_predictions(records, winner, cutoff):
    with MODEL.with_name("classifier_predictions.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id", "variant", "expected", "selected", "missed", "extra"])
        for row in records:
            actual = chosen(row, winner, cutoff)
            expected = row["expected"]
            writer.writerow([row["id"], row["variant"], ",".join(expected), ",".join(actual),
                             ",".join(sorted(set(expected) - set(actual))),
                             ",".join(sorted(set(actual) - set(expected)))])


def train(rows, extracted):
    cases = {r["id"]: r for r in rows}
    records = [{**cases[r["id"]], **r} for r in extracted]
    keys = {(r["id"], r["variant"]) for r in records}
    if len(keys) != len(records) or keys != {(k, v) for k in cases for v in ("clean", "typo")}:
        raise ValueError("Each post needs one original and one typo variant")
    x, y = training_pairs(records)
    development = [r for r in records if r["split"] == "dev"]
    test = [r for r in records if r["split"] == "test"]
    models = estimators()
    options = {}
    for name, estimator in models.items():
        estimator.fit(x, y)
        add_scores(development, name, estimator)
        options[name] = tune(development, name, GRID)
    winner = max(options, key=lambda k: (options[k]["dev"]["f1"], -options[k]["dev"]["extra"]))
    cutoff = options[winner]["cutoff"]
    baseline = tune(development, "baseline", CUTOFFS)
    model = export(winner, models[winner], cutoff)

    # Freeze the decision before scoring test posts. Check that exported JSON
    # gives the same output as the fitted library model for every candidate.
    add_scores(test, winner, models[winner])
    add_scores([r for r in records if r["split"] == "train"], winner, models[winner])
    candidates = [c for r in records for c in r["candidates"]]
    np.testing.assert_allclose([predict(model, c["values"]) for c in candidates],
                               [c[winner] for c in candidates], rtol=1e-10, atol=1e-12)

    summary = {
        "sklearn": sklearn.__version__, "seed": SEED,
        "input_sha256": {p.name: sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                         for p in (DATA, PROFILES)},
        "training_pairs": len(y), "positives": sum(y), "negatives": len(y) - sum(y),
        "blocked_training_inputs": sum(r["split"] == "train" and not r["candidates"] for r in records),
        "models": options, "tuned_baseline": baseline, "winner": winner,
        "default_cutoff": DEFAULT, "export_checked_pairs": len(candidates),
    }
    for variant in ("clean", "typo"):
        sample = [r for r in test if r["variant"] == variant]
        summary[variant] = {
            "default": evaluate(sample, "baseline", DEFAULT),
            "tuned_baseline": evaluate(sample, "baseline", baseline["cutoff"]),
            "classifier": evaluate(sample, winner, cutoff),
        }

    MODEL.write_text(json.dumps(model, allow_nan=False) + "\n", encoding="utf8")
    MODEL.with_name("classifier_results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8")
    save_predictions(test, winner, cutoff)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    rows = load_cases()
    train(rows, extract(rows))
