"""Exercise checkpoint recovery without a model download."""
import json

import pytest

from scripts import run_baseline as runner


def test_checkpoint_only_evaluates_missing_rows(tmp_path, monkeypatch):
    calls = []

    def fake_prediction(url, index, messages):
        calls.append(index)
        return {"index": index, "output": "{}", "tokens": 1, "stop": "eos"}

    monkeypatch.setattr(runner, "predict", fake_prediction)
    args = ("unused", "challenge", {"model_sha256": "test"}, tmp_path, 1)
    runner.evaluate(*args)
    assert len(calls) == 30
    path = tmp_path / "challenge.jsonl"
    path.write_bytes(b"\n".join(path.read_bytes().splitlines()[:-1]) + b'\n{"index":2')
    calls.clear()
    runner.evaluate(*args)
    assert calls == [29]
    assert len({json.loads(line)["index"] for line in path.read_bytes().splitlines()}) == 30
    with pytest.raises(ValueError, match="Incompatible"):
        runner.evaluate("unused", "challenge", {"model_sha256": "other"}, tmp_path, 1)
