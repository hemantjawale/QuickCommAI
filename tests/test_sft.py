"""Validate the exact artifacts a trainer will consume, without a GPU."""
import json
from hashlib import sha256
from collections import Counter
from random import Random

from scripts.build_sft import FRAMES, OUT, SKILLS, samples


def test_training_corpus():
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    previous_posts = set()
    for split in FRAMES:
        raw = (OUT / f"{split}.jsonl").read_bytes()
        assert sha256(raw).hexdigest() == manifest[split]["sha256"]
        rows = list(samples(split))
        Random(15).shuffle(rows)
        assert [json.loads(line) for line in raw.splitlines()] == rows
        assert len(rows) == manifest[split]["rows"]
        seen, posts, counts, agents = set(), set(), Counter(), set()
        for row in rows:
            messages = row["messages"]
            assert [m["role"] for m in messages] == ["system", "user", "assistant"]
            user, reply = [json.loads(m["content"]) for m in messages[1:]]
            assert user["author"] != user["recipient"]
            agents.add(user["recipient"])
            key = user["recipient"], user["post"]
            assert key not in seen and user["post"] not in previous_posts
            seen.add(key)
            posts.add(user["post"])
            decision = reply["decision"]
            counts[decision] += 1
            assert decision in {"IGNORE", "CLARIFY", "REPLY"}
            assert (reply["response"] is None) == (decision == "IGNORE")
            if decision == "CLARIFY":
                assert reply["response"].endswith("?")
            if reply["citations"]:
                latest = max(user["evidence"], key=lambda x: x["period_end"])
                assert latest["period_end"] <= user["as_of"]
                assert reply["citations"] == [latest["id"]]
                assert decision == "REPLY" and reply["response"] == latest["text"]
            else:
                assert not any(c.isdigit() for c in reply["response"] or "")
        assert agents == set(SKILLS)
        assert counts == manifest[split]["decisions"]
        previous_posts.update(posts)
