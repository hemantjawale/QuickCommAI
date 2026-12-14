"""The scoring rules can be tested without loading Qwen or a database."""
import json
import pytest

from scripts.run_baseline import cases, prompt
from scripts.score_baseline import assess, decode, score, summarize


def test_prompt_omits_reference():
    _, rows = cases("challenge")
    row = rows[0]
    assert row[2]["content"] not in prompt(row)
    assert prompt(row).endswith("<|im_start|>assistant\n")
    with pytest.raises(ValueError):
        prompt(row[::-1])


@pytest.mark.parametrize("split", ["test", "challenge", "validation"])
def test_perfect_reference_scores(split):
    _, rows = cases(split)
    result = summarize([assess(row, row[-1]["content"]) for row in rows])
    assert result["accuracy"] == result["macro_f1"] == result["strict"] == 1
    assert result["correct_label_citation_and_numbers"] == 1
    assert result["unsupported_number"] == result["invented_id"] == 0


def test_invalid_predictions_are_included():
    row = cases("test")[1][0]
    wrapped = "\x60\x60\x60json\n" + row[2]["content"] + "\n\x60\x60\x60"
    sample = [assess(row, wrapped), assess(row, "answer"), assess(row, "[]")]
    stats = summarize(sample)
    assert stats["accuracy"] == stats["valid_json"] == stats["usable"] == 0.33333
    assert stats["strict"] == 0
    assert stats["confusion"]["IGNORE"]["INVALID"] == 2
    assert stats["exact_citation_recall"] is None
    for value in ('{"decision":"IGNORE","decision":"REPLY"}', '{"x":NaN}'):
        assert not decode(value)[0]


def test_wrong_evidence_and_numbers():
    row = next(row for row in cases("challenge")[1] if json.loads(row[2]["content"])["citations"])
    obj = json.loads(row[2]["content"])
    obj["citations"] = ["old"]
    obj["response"] = "The pilot involved 104 merchants."
    flags = assess(row, json.dumps(obj))
    assert not flags["invented_id"] and not flags["exact"] and not flags["grounded"]
    obj["citations"] = [{"id": "old"}]
    assert not assess(row, json.dumps(obj))["invented_id"]
    obj["response"] = "We have 98765 merchants."
    assert assess(row, json.dumps(obj))["unsupported_number"]
    obj["citations"] = ["fiction"]
    assert assess(row, json.dumps(obj))["invented_id"]


def test_missing_or_duplicate_outputs_fail(tmp_path):
    digest, _ = cases("test")
    (tmp_path / "test.json").write_text(json.dumps({"dataset_sha256": digest, "split": "test"}))
    (tmp_path / "test.jsonl").write_text('{"index": 0}\n' * 440)
    with pytest.raises(ValueError, match="duplicate"):
        score(tmp_path, "test")


def test_validation_subset_is_fixed_and_balanced():
    from collections import Counter
    from scripts.check_decisions import subset
    rows = cases("validation")[1]
    ids = subset(rows)
    assert ids == subset(rows) and len(set(ids)) == 90
    assert Counter(json.loads(rows[i][-1]["content"])["decision"] for i in ids) == {
        "REPLY": 30, "CLARIFY": 30, "IGNORE": 30,
    }
