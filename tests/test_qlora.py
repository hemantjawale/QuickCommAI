import json

import pytest

from scripts.qlora_data import collate, encode, examples, probe_indices


class Tokenizer:
    eos_token_id = 0

    def apply_chat_template(self, messages, **kwargs):
        return "".join(m["content"] for m in messages) + ("\0" if len(messages) == 3 else "")

    def encode(self, text, **kwargs):
        return list(map(ord, text))


def test_masking_and_padding():
    ids, labels = encode(Tokenizer(), [{"content": s} for s in ("A", "B", "YES")])
    assert labels == [-100, -100, 89, 69, 83, 0]
    batch = collate([(ids, labels), ([4], [4])], 999)
    assert batch["attention_mask"][1] == [1] + [0] * 5
    assert batch["labels"][1] == [4] + [-100] * 5
    assert batch["input_ids"][1] == [4] + [999] * 5


def test_training_split_and_probe():
    train, val = examples("train"), examples("validation")
    assert len(train) == 2420 and len(val) == 440
    ids = probe_indices(val)
    assert len(set(ids)) == 60 and ids == probe_indices(val)
    assert set(json.loads(val[i][2]["content"])["decision"] for i in ids) == {"REPLY", "CLARIFY", "IGNORE"}
    for split in ("test", "challenge"):
        with pytest.raises(ValueError):
            examples(split)


def test_verifier_rejects_wrong_adapter():
    from scripts.verify_qlora import verify_weights

    with pytest.raises(ValueError, match="checksum"):
        verify_weights({"adapter_sha256": "wrong"}, b"untrusted", {})


def test_colab_notebook_uses_the_project_trainer():
    import ast
    from pathlib import Path

    notebook = json.loads((Path(__file__).parents[1] / "notebooks/QuickCommAI_QLoRA.ipynb").read_bytes())
    cells = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
    for code in cells:
        ast.parse("\n".join(line for line in code.splitlines() if not line.startswith("%")))
    assert any("scripts.train_qlora" in code for code in cells)
    assert "adapter_model.safetensors" in cells[-1]


def test_published_adapter_and_validation_results():
    from pathlib import Path
    from scripts.verify_qlora import verify_metrics, verify_weights

    root = Path(__file__).resolve().parents[1]
    metrics = root / "benchmarks/llm/phase17"
    model = root / "models/quickcomm-qlora"
    run = verify_metrics({name: (metrics / name).read_bytes()
                          for name in ("run.json", "before.json", "after.json")})
    weights = (model / "adapter_model.safetensors").read_bytes()
    config = json.loads((model / "adapter_config.json").read_bytes())
    assert verify_weights(run, weights, config) == 9_232_384
    assert run["adapter_sha256"] == "15a0be29189ed80102b0f90af308a6b0d38980721783f9d9c82f9be59eb6ae39"
