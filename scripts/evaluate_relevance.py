"""Measure routing without publishing, sending notifications or using live feedback."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from app import database, reranker
from app.models import Rerank, Search
from scripts.evaluate import isolated

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks" / "posts.csv"
PROFILES = ROOT / "app" / "agents.json"


def typo(text):
    # Swap two different inner letters of the longest word. Keep the meaning
    # and use the same mistake every time we run the benchmark.
    words = sorted(re.finditer("[A-Za-z]{4,}", text), key=lambda m: -len(m[0]))
    for word in words:
        for i in range(word.start() + 1, word.end() - 2):
            if text[i] != text[i + 1]:
                return text[:i] + text[i + 1] + text[i] + text[i + 2:]
    raise ValueError(f"No word suitable for a typo in {text}")


def load_cases(path=DATA):
    agents = {a["name"] for a in json.loads(PROFILES.read_text(encoding="utf8"))}
    groups, texts, ids = {}, set(), set()
    with path.open(encoding="utf8", newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        labels = row["expected"].split(",") if row["expected"] else []
        row["expected"] = labels
        key = row["id"]
        split = row["split"]
        if not key or key in ids or split not in {"train", "dev", "test"}:
            raise ValueError(f"Invalid id or split at {key}")
        ids.add(key)
        if not row["group"] or groups.setdefault(row["group"], split) != split:
            raise ValueError(f"Scenario crosses splits at {key}")
        if (row["author"] not in agents or not set(labels) <= agents - {row["author"]}
                or len(set(labels)) != len(labels) or not row["rationale"] or not row["category"]):
            raise ValueError(f"Check author, labels or annotation at {key}")
        for variant in (row["text"], typo(row["text"])):
            normalized = re.sub(r"\W", "", variant.casefold())
            if normalized in texts:
                raise ValueError(f"Repeated text at {key}")
            texts.add(normalized)
    return rows


def predict(text, author):
    # Retrieve once, then compare three ways of ordering the same nine peers.
    # Reranking at zero keeps scores for later cutoff experiments on dev.
    query = Rerank(text=text, author_agent_id=author, threshold=0, use_feedback=False)
    candidates = database.hybrid_search(Search(text=text, author_agent_id=author, limit=50),
                                        include_profiles=True)
    if len(candidates) != 9:
        raise ValueError("Expected all nine other demo agents for this comparison")
    semantic = sorted(candidates, key=lambda c: (-c["similarity"], c["company_name"]))
    result = reranker.rerank(query, candidates, {})
    return {
        "semantic": [c["company_name"] for c in semantic[:3]],
        "hybrid": [c["company_name"] for c in candidates[:3]],
        "ranked": [[c["company_name"], c["final_score"]] for c in result["matches"]],
        "skipped": "skipped" in result,
    }


def collect(rows):
    with isolated():
        with database.connect() as db:
            agents = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}
        for n, row in enumerate(rows, 1):
            pair = {kind: predict(text, agents[row["author"]])
                    for kind, text in [("clean", row["text"]), ("typo", typo(row["text"]))]}
            yield {"id": row["id"], **pair}
            if n % 25 == 0:
                print(f"Scored {n} posts and their typo variants", flush=True)


DEFAULT = Rerank(text="example").threshold
CUTOFFS = sorted({0.00001, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.25, 0.5, DEFAULT, 0.9})


def recipients(prediction, cutoff):
    return [name for name, score in prediction["ranked"] if score >= cutoff]


def ratio(a, b):
    # Missing denominators (e.g. recall on only negative posts) are undefined.
    return round(a / b, 4) if b else None


def metrics(pairs):
    hits = sent = wanted = exact = negatives = false_alerts = 0
    for expected, actual in pairs:
        hits += len(set(actual) & set(expected))
        sent += len(actual)
        wanted += len(expected)
        exact += set(expected) == set(actual)
        if not expected:
            negatives += 1
            false_alerts += bool(actual)
    return {
        "posts": len(pairs), "correct": hits, "extra": sent - hits, "missed": wanted - hits,
        "precision": ratio(hits, sent), "recall": ratio(hits, wanted),
        "f1": ratio(2 * hits, wanted + sent), "exact_sets": exact,
        "negative_posts": negatives, "false_alert_posts": false_alerts,
    }


def score(records, variant="clean", cutoff=DEFAULT):
    return metrics([(row["expected"], recipients(row[variant], cutoff)) for row in records])


def top_three(records):
    # Compare equal budgets, independently of the final notification threshold.
    positives = [r for r in records if r["expected"]]
    def hits(row, method):
        clean = row["clean"]
        names = recipients(clean, 0)[:3] if method == "reranked" else clean[method]
        return len(set(names) & set(row["expected"]))

    return {method: ratio(sum(hits(r, method) for r in positives),
                          sum(len(r["expected"]) for r in positives))
            for method in ("semantic", "hybrid", "reranked")}


def choose_cutoff(records):
    # Use clean development posts only. Break F1 ties in favour of fewer alerts.
    dev = [r for r in records if r["split"] == "dev"]
    if not dev:
        raise ValueError("Development posts required")
    sweep = {c: score(dev, cutoff=c) for c in CUTOFFS}
    best = max(sweep, key=lambda c: (sweep[c]["f1"] or 0, c))
    return best, sweep


def report(records):
    best, sweep = choose_cutoff(records)
    result = {
        "dataset_sha256": sha256(DATA.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "profiles_sha256": sha256(PROFILES.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "default_cutoff": DEFAULT, "dev_cutoff": best, "dev_sweep": sweep,
    }
    for split in ("train", "dev", "test"):
        rows = [r for r in records if r["split"] == split]
        result[split] = {
            "clean": score(rows), "typo": score(rows, "typo"),
            "clean_at_dev_cutoff": score(rows, cutoff=best),
            "typo_at_dev_cutoff": score(rows, "typo", cutoff=best),
            "clean_recall_at_3": top_three(rows),
        }
    test = [r for r in records if r["split"] == "test"]
    result["test_by_category"] = {
        category: score([r for r in test if r["category"] == category])
        for category in sorted({r["category"] for r in test})
    }
    return result


def save(rows, predictions):
    records = []
    for row, prediction in zip(rows, predictions, strict=True):
        if row["id"] != prediction["id"]:
            raise ValueError("Mismatched prediction")
        records.append({**row, **prediction})
    summary = report(records)
    folder = DATA.parent
    (folder / "relevance.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    with (folder / "predictions.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "split", "variant", "text", "expected", "actual", "missed",
                         "extra", "withdrawal_filter", "at_dev_cutoff"])
        for row in records:
            for kind in ("clean", "typo"):
                prediction = row[kind]
                actual = recipients(prediction, DEFAULT)
                expected = row["expected"]
                writer.writerow([
                    row["id"], row["split"], kind,
                    row["text"] if kind == "clean" else typo(row["text"]),
                    ",".join(expected), ",".join(actual),
                    ",".join(sorted(set(expected) - set(actual))),
                    ",".join(sorted(set(actual) - set(expected))),
                    prediction["skipped"], ",".join(recipients(prediction, summary["dev_cutoff"])),
                ])
    print(json.dumps(summary["test"], indent=2))


if __name__ == "__main__":
    cases = load_cases()
    save(cases, collect(cases))
