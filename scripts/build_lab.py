"""Rebuild public examples and the threshold chart from only seeded demo data."""

import json

from app import database
from app.lab import LabQuery, compare, models
from scripts.evaluate import isolated
from scripts.evaluate_relevance import load_cases, metrics
from app.ml.precision_features import COLUMNS, OUTPUT
from app.ml.relevance_features import ROOT

EXAMPLES = {
    "Meal deal": ("Swiggy", "Diwali discounts on food delivery orders"),
    "EV charging": ("Bajaj Auto", "Can a fellow scooter maker share access to its charging stations?"),
    "Travel": ("PhonePe", "Looking for a flight booking partner for a corporate retreat"),
    "Expired": ("Swiggy", "Lunch delivery discounts expired yesterday"),
}


def selected(result, threshold):
    ranked = sorted(result["candidates"], key=lambda r: -r["score"])
    names = [r["name"] for r in ranked if r["score"] >= threshold][:5]
    keep = result["protected"]
    if keep and keep not in names and len(names) < 5:
        names.append(keep)
    return names


def build():
    with isolated():
        with database.connect() as db:
            ids = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}

        def run(author, text):
            return compare(LabQuery(author_agent_id=ids[author], text=text))

        examples = [{"label": name, **run(*sample)} for name, sample in EXAMPLES.items()]
        audit = [(row["expected"], run(row["author"], row["text"]))
                 for row in load_cases(OUTPUT.with_name("audit.csv"))]

    # The browser can explore all 101 cutoffs without sending a model request.
    curve = []
    for step in range(101):
        m = metrics([(expected, selected(result, step / 100)) for expected, result in audit])
        curve.append([m["precision"], m["recall"], m["f1"]])
    old = metrics([(expected, result["previous"]) for expected, result in audit])
    original = json.loads(OUTPUT.with_name("audit_results.json").read_text())["all"]
    new = models()[1]
    current = metrics([(expected, selected(result, new["cutoff"])) for expected, result in audit])
    if old != original["phase11"] or current != original["phase12"]:
        raise ValueError("The API and the saved audit disagree. Check models and feature order.")
    weights = json.loads(OUTPUT.with_name("precision_results.json").read_text())["standardized_coefficients"]
    data = {"examples": examples, "curve": curve, "baseline": old, "bias": new["bias"],
            "columns": COLUMNS, "weights": [weights[k] for k in COLUMNS]}
    (ROOT / "frontend/src/lab-data.json").write_text(json.dumps(data) + "\n", encoding="utf8")


if __name__ == "__main__":
    build()
