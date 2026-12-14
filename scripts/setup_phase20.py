"""Prepare the verified Phase 19 adapter for the local Windows llama.cpp runtime."""
import json
from hashlib import sha256
from pathlib import Path
import tempfile

import gguf
import numpy as np

from scripts.run_baseline import DIGEST, MODEL_URL
from scripts.setup_llm import ROOT, fetch
from scripts.verify_qlora import check, verify_weights

PROJECT = Path(__file__).resolve().parents[1]
MODEL = PROJECT / "models/quickcomm-qlora-phase19"
WEIGHTS = "41cbefca8133347f37763d56f8493cc2de2d2959c2c21dd1ecdbe9a6f836369c"


def convert(destination):
    weights = (MODEL / "adapter_model.safetensors").read_bytes()
    config = json.loads((MODEL / "adapter_config.json").read_bytes())
    run = json.loads((PROJECT / "benchmarks/llm/phase19/run.json").read_bytes())
    check(run["adapter_sha256"] == WEIGHTS and config["lora_alpha"] == 16, "Unexpected adapter")
    verify_weights(run, weights, config)

    # Only Qwen2 projection weights were trained. Map their names to the matching
    # llama.cpp layers, leaving both rank-8 matrices in their original FP32 layout.
    offset = 8 + int.from_bytes(weights[:8], "little")
    header = json.loads(weights[8:offset])
    header.pop("__metadata__", None)
    names = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN2, 28)
    writer = gguf.GGUFWriter(destination, "qwen2")
    writer.add_type("adapter")
    writer.add_string("adapter.type", "lora")
    writer.add_float32("adapter.lora.alpha", config["lora_alpha"])
    for key, spec in header.items():
        layer, side = key.removeprefix("base_model.model.").split(".lora_")
        target = names.get_name(layer)
        check(target and side in ("A.weight", "B.weight"), "Unexpected projection")
        start, end = spec["data_offsets"]
        data = memoryview(weights)[offset + start:offset + end]
        matrix = np.frombuffer(data, dtype="<f4").reshape(spec["shape"])
        writer.add_tensor(f"{target}.weight.lora_{side[0].lower()}", matrix)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()


def setup():
    if not (ROOT / "bin/llama-completion.exe").is_file():
        raise SystemExit("First run python -m scripts.setup_llm")
    fetch(MODEL_URL, "baseline-1.5b.gguf", DIGEST)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        path = Path(temp) / "phase19.gguf"
        convert(path)
        digest = sha256(path.read_bytes()).hexdigest()
        check(digest == "5ec4349d7bbb6e36dd812df885e1da369011a661cb97158f54d8e5cf86b7c078",
              "Unexpected conversion. Use the pinned gguf version.")
        print("Converted adapter SHA-256", digest)
        path.replace(ROOT / path.name)


if __name__ == "__main__":
    setup()
