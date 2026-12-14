"""Recompute the published comparison on CPU without downloading Qwen."""
from hashlib import sha256
import json

from scripts.evaluate_qlora import ADAPTER, MODES, ROOT, held_out, score
from scripts.run_baseline import cases, prompt
from scripts.train_qlora import BASE, REVISION


def test_published_comparison():
    folder = ROOT / "benchmarks/llm/phase18"
    report = json.loads((folder / "results.json").read_bytes())
    assert (report["model"], report["revision"]) == (BASE, REVISION)
    assert report["greedy"] and report["max_new_tokens"] == 128
    weights = (ADAPTER / "adapter_model.safetensors").read_bytes()
    assert sha256(weights).hexdigest() == report["adapter_sha256"]
    for split in ("test", "challenge"):
        assert cases(split)[0] == report["digests"][split]

    for split, rows in held_out().items():
        # Rebuild the Qwen chat template independently of the GPU tokenizer.
        prompts = [prompt(row) for row in rows]
        digest = sha256(json.dumps(prompts).encode()).hexdigest()
        assert digest == report["digests"][split + "_prompts"]
        for mode in MODES:
            outputs = json.loads((folder / f"{split}_{mode}.json").read_bytes())
            assert score(rows, outputs) == report["metrics"][split][mode]
