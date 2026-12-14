"""Recompute the checked-in benchmark without any inference or external services."""
import json
from pathlib import Path

from scripts.check_decisions import subset
from scripts.run_baseline import DIGEST, cases
from scripts.score_baseline import score, summarize

ARCHIVE = Path(__file__).resolve().parents[1] / "benchmarks" / "llm"


def test_saved_generations_reproduce_scores():
    for split in ("test", "challenge"):
        stats = score(ARCHIVE, split)
        assert stats["run"]["model_sha256"] == DIGEST
        assert stats == json.loads((ARCHIVE / f"{split}_results.json").read_bytes())


def test_saved_label_diagnostic():
    digest, rows = cases("validation")
    saved = json.loads((ARCHIVE / "labels_results.json").read_bytes())
    assert saved["model_sha256"] == DIGEST and saved["dataset_sha256"] == digest
    items = [json.loads(line) for line in (ARCHIVE / "labels.jsonl").read_bytes().splitlines()]
    assert [item["index"] for item in items] == sorted(subset(rows))
    scores = summarize([{
        "predicted": item["output"], "strict": False,
        "expected": json.loads(rows[item["index"]][-1]["content"])["decision"],
    } for item in items])
    for name, value in saved["metrics"].items():
        assert scores[name] == value


def test_manual_review_includes_every_required_citation():
    reviewed = json.loads((ARCHIVE / "evidence_review.json").read_bytes())
    for split in ("test", "challenge"):
        ids = [index for group in reviewed[split].values() for index in group]
        assert sorted(ids) == [i for i, turns in enumerate(cases(split)[1])
                               if json.loads(turns[-1]["content"])["citations"]]
