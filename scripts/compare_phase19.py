"""Compare two saved adapters after training. Recheck the archive without a GPU."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from scripts.evaluate_qlora import ADAPTER, ROOT, generate, held_out, render, score
from scripts.phase19_review import review_rows, review_scores
from scripts.run_baseline import prompt
from scripts.train_qlora import BASE, REVISION, write
from scripts.verify_qlora import check, verify_metrics, verify_weights

FILES = ("run.json", "before.json", "after.json",
         "adapter/adapter_model.safetensors", "adapter/adapter_config.json")
MODELS = ("phase17", "phase19")


def panels():
    # Keep the new cases separate from the previously examined regression sets.
    return {"fresh": review_rows(), **held_out()}


def digest(prompts):
    return sha256(json.dumps(prompts).encode()).hexdigest()


def metrics(name, rows, outputs):
    return review_scores(rows, outputs) if name == "fresh" else score(rows, outputs)


def check_training(read):
    run = verify_metrics({f: read(f) for f in FILES[:3]})
    check(run.get("phase") == 19, "Expected a Phase 19 run")
    verify_weights(run, read(FILES[3]), json.loads(read(FILES[4])))
    old = json.loads((ROOT / "benchmarks/llm/phase17/run.json").read_bytes())
    verify_weights(old, (ADAPTER / "adapter_model.safetensors").read_bytes(),
                   json.loads((ADAPTER / "adapter_config.json").read_bytes()))
    return dict(phase17=old["adapter_sha256"], phase19=run["adapter_sha256"])


def verify_archive(path):
    # Read only expected members. No extraction or execution of archived files.
    with ZipFile(path) as archive:
        check(len(archive.namelist()) == len(set(archive.namelist())), "Duplicate archive members")
        return verify_files(archive.read)


def verify_files(read):
    """Use the same checks for a downloaded ZIP and the published files."""
    hashes = check_training(read)
    report = json.loads(read("comparison.json"))
    check(report["adapters"] == hashes, "Adapter mismatch")
    for name, rows in panels().items():
        check(report["prompts"][name] == digest([prompt(row) for row in rows]), "Prompt mismatch")
        for mode in MODELS:
            outputs = json.loads(read(f"{name}_{mode}.json"))
            check(report["metrics"][name][mode] == metrics(name, rows, outputs), "Score mismatch")
    print("Verified training, both adapters and all comparison scores")
    return report


def compare(out, batch):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed

    hashes = check_training(lambda name: (out / name).read_bytes())
    check(torch.cuda.is_available(), "Select a CUDA GPU")
    set_seed(17)
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
    tokenizer.padding_side = "left"
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
    base = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, quantization_config=quant,
                                               device_map={"": 0}, dtype=torch.float16)
    model = PeftModel.from_pretrained(base, str(ADAPTER), adapter_name="phase17")
    model.load_adapter(str(out / "adapter"), adapter_name="phase19")
    report = dict(adapters=hashes, model=BASE, revision=REVISION, batch=batch, gpu=torch.cuda.get_device_name(),
                  max_new_tokens=128, greedy=True, prompts={}, metrics={})
    files = list(FILES)
    for name, rows in panels().items():
        prompts = [render(tokenizer, row) for row in rows]
        check(prompts == [prompt(row) for row in rows], "Unexpected Qwen template")
        report["prompts"][name] = digest(prompts)
        report["metrics"][name] = {}
        for mode in MODELS:
            # set_adapter may enable gradients. Freeze again for inference.
            model.set_adapter(mode)
            model.requires_grad_(False)
            model.eval()
            check(model.active_adapter == mode, "Wrong adapter selected")
            print(name, mode, flush=True)
            outputs = generate(model, tokenizer, prompts, batch)
            filename = f"{name}_{mode}.json"
            write(out / filename, outputs)
            files.append(filename)
            result = metrics(name, rows, outputs)
            report["metrics"][name][mode] = result
            print("Correct", result["correct_decisions"], "of", len(rows),
                  "unwanted responses", result["wrong_engagement"], flush=True)
    write(out / "comparison.json", report)
    path = out / "QuickCommAI-Phase19.zip"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for filename in files + ["comparison.json"]:
            archive.write(out / filename, filename)
    verify_archive(path)
    print("Download", path, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path, help="Completed Phase 19 training directory on Colab")
    action.add_argument("--verify", type=Path, help="Recheck a downloaded ZIP on CPU")
    parser.add_argument("--batch", type=int, default=32)
    args = parser.parse_args()
    if args.verify:
        verify_archive(args.verify)
    else:
        compare(args.out, args.batch)
