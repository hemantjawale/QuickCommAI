"""Tune routing precision on grouped folds and development posts, then evaluate."""

import csv
from hashlib import sha256
import json

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold

from scripts.evaluate_relevance import DATA, PROFILES, load_cases, metrics, typo
from app.ml.precision_features import COLUMNS, OUTPUT, augment
from app.ml.inference import MODEL, guarded_selection, predict, select
from app.ml.relevance_features import FEATURES
from scripts.extract_features import extract
from scripts.train_classifier import SEED, estimators, export

VARIANTS = ("clean", "typo")
MAX_LOSS = 0.05
CONFIGS = {
    "original": None,
    "context_logistic": None,
    "shallow": (5, 8),
    "medium": (7, 5),
    "deep": (10, 3),
}


def prepare(rows, extracted):
    cases = {r["id"]: r for r in rows}
    records = []
    expected = {(key, variant) for key in cases for variant in VARIANTS}
    for item in extracted:
        expected.remove((item["id"], item["variant"]))
        row = cases[item["id"]]
        text = row["text"] if item["variant"] == "clean" else typo(row["text"])
        candidates = augment(text, row["author"], item["candidates"])
        records.append({**row, "text": text, "variant": item["variant"], "candidates": candidates})
    if expected:
        raise ValueError("Missing original or typo inputs")
    return records


def estimator(name):
    if name == "original":
        return estimators()["forest"]
    if name == "context_logistic":
        return estimators()["logistic"]
    depth, leaf = CONFIGS[name]
    return RandomForestClassifier(n_estimators=80, max_depth=depth, min_samples_leaf=leaf,
                                  random_state=SEED, n_jobs=1)


def matrix(records, name):
    width = len(FEATURES) if name == "original" else len(COLUMNS)
    return [c["values"][:width] for r in records for c in r["candidates"]]


def fit(records, name):
    if any(r["split"] != "train" for r in records):
        raise ValueError("Only training posts may be fitted")
    y = [int(c["name"] in r["expected"]) for r in records for c in r["candidates"]]
    return estimator(name).fit(matrix(records, name), y)


def assign(records, name, model):
    scores = iter(model.predict_proba(matrix(records, name))[:, 1])
    for row in records:
        row[name] = [float(next(scores)) for _ in row["candidates"]]


def folds(training):
    # An entire scenario, including every spelling variant, stays together.
    groups = [r["group"] for r in training]
    for a, b in GroupKFold(n_splits=5).split(training, groups=groups):
        yield [training[i] for i in a], [training[i] for i in b]


def decisions(row, name, cutoff):
    return select(row["candidates"], row[name], cutoff)


def measure(records, name, cutoff):
    return {v: metrics([(r["expected"], decisions(r, name, cutoff))
                        for r in records if r["variant"] == v]) for v in VARIANTS}


def allowed(result, baseline):
    # Compare recall as counts, so rounding cannot hide a drop over 5 points.
    for variant in VARIANTS:
        old, new = baseline[variant], result[variant]
        total = old["correct"] + old["missed"]
        if old["correct"] - new["correct"] > MAX_LOSS * total:
            return False
    return True


def choose(training, dev, original_cutoff):
    if any(r["split"] != "train" for r in training) or any(r["split"] != "dev" for r in dev):
        raise ValueError("Keep test posts out of model selection")
    samples = {"grouped": training, "dev": dev}
    base = {k: measure(rows, "original", original_cutoff) for k, rows in samples.items()}
    options = {}
    for name in CONFIGS:
        for step in range(1, 100):
            cutoff = step / 100
            scores = {}
            for k, rows in samples.items():
                scores[k] = measure(rows, name, cutoff)
                if not allowed(scores[k], base[k]):
                    break
            else:
                # Give originals and typos equal weight on both validation sets.
                results = [s[v] for s in scores.values() for v in VARIANTS]
                key = (sum(r["precision"] or 0 for r in results),
                       sum(r["recall"] or 0 for r in results))
                if name not in options or key > options[name][0]:
                    options[name] = (key, {"cutoff": cutoff, **scores})
    winner = max(options, key=lambda k: options[k][0])
    return winner, {k: v[1] for k, v in options.items()}, base


def train(rows, extracted):
    records = prepare(rows, extracted)
    training, dev, test = [[r for r in records if r["split"] == s] for s in ("train", "dev", "test")]
    original = json.loads(MODEL.read_text(encoding="utf8"))
    fitted = {}
    for name in CONFIGS:
        for learn, validate in folds(training):
            assign(validate, name, fit(learn, name))
        fitted[name] = fit(training, name)
        assign(dev, name, fitted[name])

    # Freeze the model and cutoff before computing test performance.
    winner, options, base = choose(training, dev, original["cutoff"])
    cutoff = options[winner]["cutoff"]
    model = fitted[winner]
    kind = "logistic" if winner == "context_logistic" else "forest"
    saved = export(kind, model, cutoff)
    columns = FEATURES if winner == "original" else COLUMNS
    saved["features"] = columns
    saved["configuration"] = winner
    print(winner, cutoff, flush=True)
    for row in dev + test:
        row["phase11"] = [predict(original, c["values"][:len(FEATURES)]) for c in row["candidates"]]
    if measure(dev, "phase11", original["cutoff"]) != base["dev"]:
        raise ValueError("Reproduced Phase 11 baseline differs from saved model")
    assign(test, winner, model)
    for sample in (training, dev, test):
        x = matrix(sample, winner)
        np.testing.assert_allclose([predict(saved, v, columns) for v in x],
                                   model.predict_proba(x)[:, 1], atol=1e-12, rtol=1e-10)
    before = measure(test, "phase11", original["cutoff"])
    raw = measure(test, winner, cutoff)
    for row in test:
        old = decisions(row, "phase11", original["cutoff"])
        row["final"], _ = guarded_selection(row["text"], row["candidates"], row[winner], cutoff, old)
    after = {v: metrics([(r["expected"], r["final"]) for r in test if r["variant"] == v])
             for v in VARIANTS}
    report = {"seed": SEED, "max_recall_loss": MAX_LOSS, "winner": winner,
              "hashes": {p.name: sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                         for p in (DATA, PROFILES, MODEL)},
              "baseline_cutoff": original["cutoff"], "validation_baseline": base,
              "validation_options": options, "phase11": before, "unguarded": raw, "phase12": after,
              "recall_guard_passed": allowed(after, before)}
    if kind == "forest":
        report["impurity_importance"] = dict(zip(columns, model.feature_importances_.tolist()))
    else:
        report["standardized_coefficients"] = dict(zip(columns, model.steps[1][1].coef_[0].tolist()))
    OUTPUT.write_text(json.dumps(saved, allow_nan=False) + "\n", encoding="utf8")
    OUTPUT.with_name("precision_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    with OUTPUT.with_name("precision_predictions.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id", "variant", "expected", "phase11", "unguarded", "phase12", "extra", "missed"])
        for r in test:
            old = decisions(r, "phase11", original["cutoff"])
            new = r["final"]
            writer.writerow([r["id"], r["variant"], ",".join(r["expected"]), ",".join(old),
                             ",".join(decisions(r, winner, cutoff)), ",".join(new),
                             ",".join(sorted(set(new) - set(r["expected"]))),
                             ",".join(sorted(set(r["expected"]) - set(new)))])
    print(json.dumps([before, after], indent=2))


if __name__ == "__main__":
    rows = load_cases()
    train(rows, extract(rows))
