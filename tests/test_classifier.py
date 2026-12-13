"""Check the offline classifier and make data leakage hard to reintroduce."""

import json

import pytest

from app.ml.inference import MODEL, predict, select
from scripts.preview_classifier import preview


def test_selection_respects_cutoff_and_limit():
    rows = [{"name": str(i)} for i in range(7)]
    assert select(rows, [0, .1, .2, .3, .4, .5, .6], .5) == ["6", "5"]
    assert select(rows, [1] * 7, .1) == ["0", "1", "2", "3", "4"]
    assert select([], [], .5) == []


def test_artifact_requires_same_features():
    model = json.loads(MODEL.read_text(encoding="utf8"))
    with pytest.raises(ValueError):
        predict(model, [0])


def test_offline_preview_excludes_author_and_honours_withdrawals():
    result = preview("Airtel", "Our first fitness tracker needs an ecommerce launch partner")
    assert len(result["scores"]) == 9 and "Airtel" not in result["scores"]
    assert all(0 <= score <= 1 for score in result["scores"].values())
    assert preview("Swiggy", "Food sale cancelled")["selected"] == []


def test_split_isolation():
    pytest.importorskip("sklearn")
    from scripts.train_classifier import training_pairs, tune

    def row(split, value):
        return {"split": split, "variant": "clean", "expected": ["a"], "candidates": [
            {"name": "a", "values": [value], "score": value},
            {"name": "b", "values": [0], "score": 0},
        ]}

    rows = [row("train", .1), row("dev", .5), row("test", .9)]
    assert training_pairs(rows) == ([[.1], [0]], [1, 0])
    assert tune(rows, "score", [.1, .5, .9])["cutoff"] == .5


def test_json_inference_matches_all_estimators():
    pytest.importorskip("sklearn")
    from scripts.train_classifier import FEATURES, estimators, export

    x = [[i / 100] * len(FEATURES) for i in range(100)]
    y = [int(i >= 60) for i in range(100)]
    for name, estimator in estimators().items():
        estimator.fit(x, y)
        model = json.loads(json.dumps(export(name, estimator, .5)))
        assert [predict(model, row) for row in x] == pytest.approx(estimator.predict_proba(x)[:, 1])
