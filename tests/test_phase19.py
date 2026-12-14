"""Exercise the data and safety checks without loading an LLM."""
from collections import Counter
from hashlib import sha256
import json
import re

from scripts.build_phase19 import DEST, extra
from scripts.run_baseline import cases
from scripts.score_baseline import valid_contract


def inputs(rows):
    return {r[1]["content"] for r in rows}


def test_supplement_is_reproducible_and_separate():
    seen = set().union(*(inputs(cases(k)[1]) for k in ("train", "validation", "test", "challenge")))
    manifest = json.loads((DEST / "manifest.json").read_bytes())
    posts = set()
    for split, size in (("train", 836), ("validation", 209)):
        raw = (DEST / f"{split}.jsonl").read_bytes()
        rows = [json.loads(line)["messages"] for line in raw.splitlines()]
        assert sha256(raw).hexdigest() == manifest[split]["sha256"]
        assert sorted(map(str, rows)) == sorted(str(x["messages"]) for x in extra(split))
        keys = inputs(rows)
        assert len(keys) == size == len(rows) and not seen.intersection(keys)
        seen.update(keys)
        phrases = {json.loads(r[1]["content"])["post"] for r in rows}
        assert not posts.intersection(phrases)
        posts.update(phrases)
        counts = Counter()
        for _, user, answer in rows:
            data, target = [json.loads(m["content"]) for m in (user, answer)]
            assert valid_contract(target)
            assert data["author"] != data["recipient"]
            facts = data["evidence"]
            if target["citations"]:
                old, new = sorted(facts, key=lambda item: item["period_end"])
                assert new["period_end"] <= data["as_of"]
                assert target["citations"] == [new["id"]] and target["response"] == new["text"]
                a, b = [int(re.search(r"included (\d+)", x["text"])[1]) for x in (old, new)]
                counts[(a < b, facts[0] == new)] += 1
            elif facts:
                assert target["decision"] == "CLARIFY" and facts[0]["period_end"] > data["as_of"]
        assert len(counts) == 4 and set(counts.values()) == {size // 19}

from scripts.phase19_review import review_rows, review_scores, verified_quote


def test_review_is_new_and_exercises_unseen_wording():
    rows = review_rows()
    old = {json.loads(row[1]["content"])["post"] for k in ("train", "validation", "test", "challenge")
           for row in cases(k)[1]}
    old.update(json.loads(x["messages"][1]["content"])["post"]
               for k in ("train", "validation") for x in extra(k))
    assert len(rows) == len(inputs(rows)) == 48
    assert all(json.loads(row[1]["content"])["post"] not in old for row in rows)
    outputs = []
    for i, row in enumerate(rows):
        answer = json.loads(row[2]["content"])
        if answer["decision"] != "IGNORE" and not answer["citations"]:
            answer["response"] = "Example"
        outputs.append(dict(index=i, output=json.dumps(answer), limit=False))
    stats = review_scores(rows, outputs)
    assert stats["strict_direct_replies"] == 12
    assert stats["verified_report_replies"] == 8
    assert stats["blocked_report_replies"] == 0


def test_guard_catches_phase18_error_and_ambiguous_reports():
    from scripts.evaluate_qlora import ROOT

    case = cases("challenge")[1][25]
    user = json.loads(case[1]["content"])
    outputs = json.loads((ROOT / "benchmarks/llm/phase18/challenge_adapter.json").read_bytes())
    good = case[2]["content"]
    assert verified_quote(user, good)
    assert not verified_quote(user, outputs[25]["output"])
    for evidence in ([], [user["evidence"][0]] * 2, [{"id": "x"}],
                     [user["evidence"][0], dict(user["evidence"][0], id="conflict")]):
        assert not verified_quote(dict(user, evidence=evidence), good)
    assert not verified_quote(dict(user, as_of="2024-01-01"), good)
    assert not verified_quote(user, "invalid")


def test_phase19_development_only():
    import pytest
    from scripts.train_qlora import development_data
    from scripts.qlora_data import examples, FORMAT

    train, val, hashes = development_data(True)
    assert (len(train), len(val)) == (3256, 649)
    assert set(hashes) == {"train", "validation", "phase19/train", "phase19/validation"}
    assert all(row[0]["content"].count(FORMAT) == 1 for row in train + val)
    for k in ("test", "challenge", "fresh"):
        with pytest.raises(ValueError):
            examples(k, supplement=True)


def test_comparison_round_trip_and_tamper_detection(tmp_path, monkeypatch):
    import pytest
    from zipfile import ZipFile
    from scripts import compare_phase19 as compare

    # Exercise the error path for the scoring archive
    # with deliberately invalid predictions, independent of weight verification.
    monkeypatch.setattr(compare, "check_training", lambda read: {})
    report = dict(adapters={}, metrics={}, prompts={})
    files = {}
    for name, rows in compare.panels().items():
        report["prompts"][name] = compare.digest([compare.prompt(row) for row in rows])
        outputs = [dict(index=i, output="invalid", limit=True) for i in range(len(rows))]
        result = compare.metrics(name, rows, outputs)
        assert result["correct_decisions"] == 0
        report["metrics"][name] = {mode: result for mode in compare.MODELS}
        for mode in compare.MODELS:
            files[f"{name}_{mode}.json"] = outputs

    def store():
        with ZipFile(tmp_path / "run.zip", "w") as archive:
            for name, data in {**files, "comparison.json": report}.items():
                archive.writestr(name, json.dumps(data))
        return tmp_path / "run.zip"

    assert compare.verify_archive(store()) == report
    report["metrics"]["fresh"]["phase19"]["correct_decisions"] = 1
    with pytest.raises(ValueError, match="Score mismatch"):
        compare.verify_archive(store())


def test_phase19_notebook_order_and_syntax():
    import ast

    nb = json.loads((DEST.parents[2] / "notebooks/QuickCommAI_Phase19.ipynb").read_bytes())
    cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    for code in cells:
        ast.parse("\n".join(line for line in code.splitlines() if not line.startswith("%")))
    assert len(cells) == 5
    assert "development_data(True)" in cells[1]
    assert "scripts.train_qlora" in cells[2] and "--phase19" in cells[2]
    assert "scripts.compare_phase19" in cells[3]
    assert "--verify" in cells[4] and "files.download" in cells[4]


def test_published_phase19_run():
    from scripts.compare_phase19 import ROOT, verify_files

    def read(name):
        if name.startswith("adapter/"):
            return (ROOT / "models/quickcomm-qlora-phase19" / name.split("/")[1]).read_bytes()
        return (ROOT / "benchmarks/llm/phase19" / name).read_bytes()

    report = verify_files(read)
    assert report["adapters"]["phase19"] == "41cbefca8133347f37763d56f8493cc2de2d2959c2c21dd1ecdbe9a6f836369c"
    assert report["adapters"]["phase17"] != report["adapters"]["phase19"]
    fresh = report["metrics"]["fresh"]["phase19"]
    # All eight values matched their citations, but the model paraphrased each sentence.
    assert fresh["counts"]["grounded"] == 8
    assert fresh["verified_report_replies"] == 0
    assert fresh["blocked_report_replies"] == 8
