"""Verify local Colab exports with the existing CPU environment. No pickle or GPU."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.qlora_data import probe_indices
from scripts.score_baseline import assess, summarize
from scripts.train_qlora import BASE, REVISION, MODULES, development_data


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_metrics(files):
    run = json.loads(files["run.json"])
    check(run["model"] == BASE and run["revision"] == REVISION, "Unexpected base model")
    phase = run.get("phase", 17)
    check(phase in (17, 19), "Unknown experiment")
    train, val, hashes = development_data(phase == 19)
    check(hashes == run["datasets"], "Data changed")
    check((len(train), len(val)) == (run["train_rows"], run["validation_rows"]), "Wrong split sizes")
    for stage, file in (("base", "before.json"), ("after", "after.json")):
        rows = json.loads(files[file])
        check([r["index"] for r in rows] == probe_indices(val), "Changed validation sample")
        scores = summarize([assess(val[r["index"]], r["output"]) for r in rows])
        check(scores == run[stage], "Cannot reproduce scores")
    history = run["history"]
    check([e["epoch"] for e in history] == list(range(1, run["epochs"] + 1)), "Missing epoch")
    best = min(history, key=lambda e: e["validation_loss"])
    check(best["epoch"] == run["best_epoch"], "Wrong checkpoint selected")
    return run


def verify_weights(run, weights, config):
    check(sha256(weights).hexdigest() == run["adapter_sha256"], "Adapter checksum mismatch")
    check(config["base_model_name_or_path"] == BASE and config["r"] == run["rank"]
          and set(config["target_modules"]) == set(MODULES), "Unexpected adapter configuration")
    # Safetensors starts with an eight-byte header length and a JSON tensor map.
    start = 8 + int.from_bytes(weights[:8], "little")
    tensors = json.loads(weights[8:start])
    tensors.pop("__metadata__", None)
    check(len(tensors) == 28 * len(MODULES) * 2, "Missing Qwen LoRA matrices")
    count = 0
    for key, spec in tensors.items():
        check(spec["dtype"] == "F32" and ".lora_" in key, "Unexpected tensor")
        a, b = spec["data_offsets"]
        matrix = np.frombuffer(memoryview(weights)[start + a:start + b], dtype="<f4")
        check(matrix.size == np.prod(spec["shape"]) and np.isfinite(matrix).all(), "Invalid values")
        check(np.any(matrix), f"Untrained matrix: {key}")
        count += matrix.size
    check(count == run["trainable"], "Parameter count mismatch")
    return count


def verify(path):
    with ZipFile(path) as bundle:
        files = {name: bundle.read(name) for name in ("run.json", "before.json", "after.json")}
        run = verify_metrics(files)
        count = verify_weights(run, bundle.read("adapter/adapter_model.safetensors"),
                               json.loads(bundle.read("adapter/adapter_config.json")))
    print("Verified", count, "parameters and both validation probes")
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    verify(parser.parse_args().archive)
