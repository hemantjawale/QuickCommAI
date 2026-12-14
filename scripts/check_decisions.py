"""Isolate decision quality from JSON formatting on a fixed validation subset."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from random import Random

from scripts.run_baseline import ROOT, DIGEST, MODEL_URL, PARAMS, cases, fetch, predict, server
from scripts.score_baseline import LABELS, summarize


PREFIX = '{"decision":"'
FORCED = {**PARAMS, "n_predict": 8, "grammar": 'root ::= "REPLY" | "CLARIFY" | "IGNORE"'}


def subset(rows):
    # Sample 30 per gold label. Shuffle to avoid runs of a single class.
    rng = Random(16)
    indices = []
    for label in LABELS:
        candidates = [i for i, messages in enumerate(rows)
                      if json.loads(messages[2]["content"])["decision"] == label]
        indices.extend(rng.sample(candidates, 30))
    rng.shuffle(indices)
    return indices


def diagnostic(url, out, slots):
    digest, rows = cases("validation")
    indices = subset(rows)

    def decision(i):
        return predict(url, i, rows[i], params=FORCED, prefix=PREFIX)

    assessed = []
    with ThreadPoolExecutor(slots) as pool, (out / "labels.jsonl").open("wb") as log:
        for item in pool.map(decision, indices):
            label = item["output"]
            if label not in LABELS:
                raise ValueError(f"Label constraint failed: {label!r}")
            expected = json.loads(rows[item["index"]][2]["content"])["decision"]
            assessed.append(dict(expected=expected, predicted=label, strict=False))
            log.write((json.dumps(item) + "\n").encode())
            log.flush()
            if len(assessed) % 10 == 0:
                print(len(assessed), "of", len(indices), flush=True)
    scores = summarize(assessed)
    fields = ("rows", "confusion", "by_class", "accuracy", "macro_precision", "macro_recall", "macro_f1")
    return {"split": "validation", "dataset_sha256": digest, "model_sha256": DIGEST,
            "prefix": PREFIX, "params": FORCED, "metrics": {key: scores[key] for key in fields}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT.parent / "baseline")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    model = fetch(MODEL_URL, "baseline-1.5b.gguf", DIGEST)
    with server(model, 12, 4, args.out / "labels.log") as url:
        result = diagnostic(url, args.out, 12)
    (args.out / "labels_results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(result["metrics"])
