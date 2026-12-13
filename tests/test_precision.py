"""Keep model selection separate from the final offline preview."""

import json

import pytest

from app.ml.precision_features import COLUMNS, OUTPUT
from app.ml.inference import guarded_selection
from scripts.preview_classifier import preview


def test_protect_top_choice_even_if_models_agree_on_second():
    rows = [{"name": "Bank"}, {"name": "Shop"}]
    result = guarded_selection("We need help", rows, [.01, .8], .3, ["Bank", "Shop"])
    assert result == (["Shop", "Bank"], "Bank")
    for text in ("We need help but the offer ended", "Warehouse news"):
        assert guarded_selection(text, rows, [.01, .8], .3, ["Bank"]) == (["Shop"], None)
    full = [{"name": str(i)} for i in range(5)]
    assert guarded_selection("Seeking partners", full, [1] * 5, .3, ["Bank"])[1] is None


def test_precision_preview_and_legacy_preview():
    assert json.loads(OUTPUT.read_text())["features"] == COLUMNS
    text = "Can a fellow scooter maker share access to its charging stations?"
    result = preview("Bajaj Auto", text, precision=True)
    assert result["fallback"] == "Ather Energy"
    assert "Ather Energy" in result["selected"]
    assert "Bajaj Auto" not in result["selected"]
    assert preview("Swiggy", "Lunch coupon expired", precision=True)["selected"] == []


def test_grouped_validation_and_holdout_isolation():
    pytest.importorskip("sklearn")
    from scripts.train_precision import choose, fit, folds

    rows = [{"group": i, "variant": v} for i in range(10) for v in ("clean", "typo")]
    seen = []
    for a, b in folds(rows):
        assert {r["group"] for r in a}.isdisjoint(r["group"] for r in b)
        seen.extend(id(r) for r in b)
    assert sorted(seen) == sorted(map(id, rows))
    with pytest.raises(ValueError):
        choose([], [{"split": "test"}], .24)
    with pytest.raises(ValueError):
        fit([{"split": "dev"}], "context_logistic")


def test_recall_floor_for_each_variant():
    pytest.importorskip("sklearn")
    from scripts.train_precision import allowed

    prior = {v: {"correct": 16, "missed": 4} for v in ("clean", "typo")}
    assert allowed({**prior, "clean": {"correct": 15, "missed": 5}}, prior)
    assert not allowed({**prior, "typo": {"correct": 14, "missed": 6}}, prior)
