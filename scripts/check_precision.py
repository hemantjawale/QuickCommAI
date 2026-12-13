"""Compare the two frozen models on fresh stress cases. No training here."""

import csv
import json

from app import database
from scripts.evaluate import isolated
from scripts.evaluate_relevance import load_cases, metrics
from app.ml.precision_features import augment, COLUMNS, OUTPUT
from app.ml.inference import guarded_selection, predict, select, MODEL
from app.ml.relevance_features import FEATURES, features


def route(model, candidates):
    columns = COLUMNS if model["features"] == COLUMNS else FEATURES
    scores = [predict(model, c["values"][:len(columns)], columns) for c in candidates]
    return select(candidates, scores, model["cutoff"])


def challenge(dataset):
    cases = load_cases(OUTPUT.with_name(dataset + ".csv"))
    previous = load_cases()
    for earlier in ("challenge", "confirmation"):
        if earlier == dataset:
            break
        previous += load_cases(OUTPUT.with_name(earlier + ".csv"))
    known = {r["text"].casefold() for r in previous}
    if any(r["text"].casefold() in known for r in cases):
        raise ValueError("Repeated benchmark post")
    models = {name: json.loads(path.read_text(encoding="utf8"))
              for name, path in [("phase11", MODEL), ("unguarded", OUTPUT)]}
    with isolated():
        with database.connect() as db:
            agents = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}
        for row in cases:
            candidates = features(row["text"], agents[row["author"]])
            enriched = augment(row["text"], row["author"], candidates)
            row["phase11"] = route(models["phase11"], enriched)
            model = models["unguarded"]
            columns = COLUMNS if model["features"] == COLUMNS else FEATURES
            scores = [predict(model, c["values"][:len(columns)], columns) for c in enriched]
            row["unguarded"] = select(enriched, scores, model["cutoff"])
            row["phase12"], _ = guarded_selection(row["text"], enriched, scores,
                                                   model["cutoff"], row["phase11"])

    report = {}
    methods = ["phase11", "unguarded", "phase12"]
    for category in ["all", *sorted({r["category"] for r in cases})]:
        sample = [r for r in cases if category == "all" or r["category"] == category]
        report[category] = {name: metrics([(r["expected"], r[name]) for r in sample]) for name in methods}
    OUTPUT.with_name(dataset + "_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    with OUTPUT.with_name(dataset + "_predictions.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id", "expected", *methods])
        for row in cases:
            writer.writerow([row["id"], *[",".join(row[k]) for k in ("expected", *methods)]])
    print(report["all"])


if __name__ == "__main__":
    challenge("challenge")
    challenge("confirmation")
    challenge("audit")
