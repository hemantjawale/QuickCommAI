import json
import re
from unittest.mock import Mock

import pytest

from scripts.evaluate_qlora import held_out, render, score


def test_reference_never_reaches_model():
    tokenizer = Mock()
    row = held_out()["challenge"][0]
    render(tokenizer, row)
    tokenizer.apply_chat_template.assert_called_once_with(
        row[:2], tokenize=False, add_generation_prompt=True
    )


def test_reversal_keeps_dates_and_changes_the_correct_value():
    splits = held_out()
    originals = [r for r in splits["test"] if json.loads(r[2]["content"])["citations"]]
    assert len(originals) == 44
    for old, new in zip(originals, splits["reversed_values"], strict=True):
        before, after = [json.loads(r[1]["content"]) for r in (old, new)]
        first, second = before["evidence"]
        a, b = [re.search(r"\d+", e["text"])[0] for e in (first, second)]
        first["text"] = first["text"].replace(a, b)
        second["text"] = second["text"].replace(b, a)
        assert before == after
        older, latest = sorted(after["evidence"], key=lambda e: e["period_end"])
        assert int(re.search(r"\d+", latest["text"])[0]) > int(re.search(r"\d+", older["text"])[0])
        expected = json.loads(new[2]["content"])
        assert expected["response"] == latest["text"]
        assert expected["citations"] == [latest["id"]]


def test_scoring_counts_all_rows():
    rows = held_out()["test"]
    outputs = [dict(index=i, output=r[2]["content"], limit=False) for i, r in enumerate(rows)]
    result = score(rows, outputs)
    assert result["correct_decisions"] == 440
    assert result["fact_exact"] == 44
    assert result["wrong_engagement"] == 0
    for invalid in (outputs[:-1], outputs + outputs[:1], outputs[::-1]):
        with pytest.raises(ValueError, match="Missing or reordered"):
            score(rows, invalid)
