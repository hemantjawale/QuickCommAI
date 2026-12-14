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
