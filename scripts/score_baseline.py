"""Score all held-out rows, counting malformed decisions as errors."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from scripts.run_baseline import ROOT, cases

LABELS = ("REPLY", "CLARIFY", "IGNORE")


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate key")
    return dict(pairs)


def reject_constant(value):
    raise ValueError(value)


def decode(text):
    try:
        value = json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)
    except ValueError:
        return False, {}
    return True, value if isinstance(value, dict) else {}


def valid_contract(obj):
    if set(obj) != {"decision", "response", "citations"} or obj["decision"] not in LABELS:
        return False
    refs, reply = obj["citations"], obj["response"]
    if not isinstance(refs, list) or not all(isinstance(r, str) and r.strip() for r in refs):
        return False
    if obj["decision"] == "IGNORE":
        return reply is None and not refs
    return isinstance(reply, str) and bool(reply.strip())


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def assess(messages, raw):
    user, expected = [json.loads(turn["content"]) for turn in messages[1:]]
    valid_json, answer = decode(raw)
    strict = valid_contract(answer)
    # Track Markdown wrapping separately. Never extract JSON from prose.
    fence = re.fullmatch(r"\s*\x60{3}(?:json)?\s*(.*?)\s*\x60{3}\s*", raw, re.S | re.I)
    if fence:
        _, answer = decode(fence[1])
    predicted = answer.get("decision")
    if predicted not in LABELS:
        predicted = "INVALID"
    required = expected["citations"]
    refs = answer.get("citations")
    cited = isinstance(refs, list) and bool(refs)
    allowed = {e["id"] for e in user["evidence"]}
    # An evidence object may carry a real ID but still violate the required list of strings.
    ids = [r.get("id") if isinstance(r, dict) else r for r in refs] if cited else []
    invented = any(isinstance(r, str) and r not in allowed for r in ids)
    reply = answer.get("response")
    values = numbers(reply) if isinstance(reply, str) else set()
    # A flag for review, not a general detector of hallucinations.
    expected_values = numbers(expected["response"]) if required else set()
    source_numbers = numbers(user["post"] + " " + user["as_of"])
    for evidence in user["evidence"]:
        source_numbers |= numbers(evidence["text"] + " " + evidence["period_end"])
    return dict(expected=expected["decision"], predicted=predicted, valid_json=valid_json,
                strict=strict, usable=valid_contract(answer), required=bool(required), cited=cited,
                exact=bool(required) and refs == required, invented_id=invented,
                unsupported_number=bool(values - source_numbers),
                grounded=bool(required) and refs == required and predicted == "REPLY"
                and valid_contract(answer) and values == expected_values)


def ratio(n, d):
    return round(n / d, 5) if d else None


def summarize(rows):
    n = len(rows)
    matrix = {label: {pred: 0 for pred in (*LABELS, "INVALID")} for label in LABELS}
    counts = Counter()
    for row in rows:
        matrix[row["expected"]][row["predicted"]] += 1
        counts.update(k for k, v in row.items() if v is True)
    classes = {}
    for label in LABELS:
        correct = matrix[label][label]
        called = sum(c[label] for c in matrix.values())
        actual = sum(matrix[label].values())
        classes[label] = {"support": actual, "precision": ratio(correct, called) or 0,
                          "recall": ratio(correct, actual) or 0,
                          "f1": ratio(2 * correct, actual + called) or 0}
    rates = {key: ratio(counts[key], n) for key in
             ("valid_json", "strict", "usable", "invented_id", "unsupported_number")}
    correct = sum(r["expected"] == r["predicted"] for r in rows)
    strict_correct = sum(r["strict"] and r["expected"] == r["predicted"] for r in rows)
    for metric in ("precision", "recall", "f1"):
        rates["macro_" + metric] = ratio(sum(c[metric] for c in classes.values()), len(LABELS))
    return {
        "rows": n, "counts": dict(counts), "confusion": matrix, "by_class": classes,
        "accuracy": ratio(correct, n), "strict_contract_and_correct_label": ratio(strict_correct, n),
        **rates, "citations_required": counts["required"], "cited": counts["cited"],
        "exact_citation_recall": ratio(counts["exact"], counts["required"]),
        "exact_citation_precision": ratio(counts["exact"], counts["cited"]),
        "correct_label_citation_and_numbers": ratio(counts["grounded"], counts["required"]),
    }


def score(folder, split):
    digest, dataset = cases(split)
    metadata = json.loads((folder / f"{split}.json").read_bytes())
    if metadata["dataset_sha256"] != digest or metadata["split"] != split:
        raise ValueError("Wrong reference set")
    predictions = [json.loads(line) for line in (folder / f"{split}.jsonl").read_bytes().splitlines()]
    predictions.sort(key=lambda r: r["index"])
    if [p["index"] for p in predictions] != list(range(len(dataset))):
        raise ValueError("Incomplete or duplicate predictions")
    assessed = [assess(turns, item["output"]) for turns, item in zip(dataset, predictions, strict=True)]
    stats = summarize(assessed)
    stats["token_limit_hits"] = sum(p["stop"] == "limit" for p in predictions)
    return {"run": metadata, "metrics": stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT.parent / "baseline")
    parser.add_argument("--splits", nargs="+", default=["challenge", "test"],
                        choices=["challenge", "test", "validation"])
    args = parser.parse_args()
    for split in args.splits:
        report = json.dumps(score(args.folder, split), indent=2) + "\n"
        (args.folder / f"{split}_results.json").write_text(report, encoding="utf8")
        print(split, report)
