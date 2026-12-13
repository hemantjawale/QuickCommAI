"""Check the benchmark independently of any particular model's accuracy."""

from collections import Counter
import csv

import pytest

import scripts.evaluate_relevance as bench


def test_dataset_contract():
    rows = bench.load_cases()
    assert Counter(r["split"] for r in rows) == {"train": 150, "dev": 50, "test": 50}
    assert len({r["group"] for r in rows}) == 50
    for split in ("train", "dev", "test"):
        sample = [r for r in rows if r["split"] == split]
        assert len({r["category"] for r in sample}) == 10
        assert sum(not r["expected"] for r in sample) == len(sample) * 3 // 10
        assert all(bench.typo(r["text"]) != r["text"] for r in sample)


@pytest.mark.parametrize("field,value", [
    ("split", "test"), ("expected", "Swiggy"), ("expected", "Unknown"),
    ("expected", "Paytm,Paytm"), ("text", "Save 60 rupees on your next lunch delivery!"),
])
def test_rejects_leaks_and_bad_labels(tmp_path, field, value):
    with bench.DATA.open(encoding="utf8") as source:
        rows = list(csv.DictReader(source))[:2]
    rows[1][field] = value
    path = tmp_path / "bad.csv"
    with path.open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError):
        bench.load_cases(path)


def test_counts_include_missed_recipients_and_unwanted_alerts():
    result = bench.metrics([(["a", "b"], ["a"]), ([], ["c"]), ([], [])])
    assert result["precision"] == result["recall"] == result["f1"] == 0.5
    assert result["false_alert_posts"] == 1
    assert result["exact_sets"] == 1
    assert bench.metrics([(["a"], [])])["precision"] is None


def test_cutoff_ignores_test_labels():
    row = {"expected": ["a"], "clean": {"ranked": [["a", 0.5], ["b", 0.25]]}}
    development = dict(row, split="dev")
    holdout = dict(row, split="test", expected=["a", "b"])
    assert bench.choose_cutoff([development, holdout, holdout])[0] == 0.5


def test_benchmark_matches_real_routing():
    # Check a successful promotion, a missed opportunity and a withdrawal.
    cases = {r["id"]: r for r in bench.load_cases()}
    with bench.isolated():
        with bench.database.connect() as db:
            agents = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}
        for key in ("group-orders-1", "wifi-1", "recharge-end-1"):
            row = cases[key]
            author = agents[row["author"]]
            prediction = bench.predict(row["text"], author)
            query = bench.Rerank(text=row["text"], author_agent_id=author)
            live = bench.reranker.rank_candidates(query)
            assert bench.recipients(prediction, query.threshold) == [
                match["company_name"] for match in live["matches"]
            ]
            assert prediction["skipped"] == ("skipped" in live)
