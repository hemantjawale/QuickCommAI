"""Compare the frozen Qwen base and Phase 17 adapter on identical unseen prompts."""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from scripts.qlora_data import FORMAT
from scripts.run_baseline import cases
from scripts.score_baseline import assess, summarize
from scripts.train_qlora import BASE, REVISION, write
from scripts.verify_qlora import check, verify_weights

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "models/quickcomm-qlora"
SPLITS = ("challenge", "test", "reversed_values")
MODES = ("base", "adapter")
CHALLENGE = "329819ad80ca72a7f9730fd49b33484f4b8e4decbdce192ffa01d03fae04ca85"


def reverse_values(row):
    # Swap only the two values. Preserve evidence order, dates and citation IDs.
    data = json.loads(row[1]["content"])
    a, b = data["evidence"]
    first, second = [re.findall(r"\d+", x["text"]) for x in (a, b)]
    check(len(first) == len(second) == 1, "Expected one metric per record")
    a["text"] = a["text"].replace(first[0], second[0])
    b["text"] = b["text"].replace(second[0], first[0])
    latest = max((a, b), key=lambda x: x["period_end"])
    target = json.loads(row[2]["content"])
    check([latest["id"]] == target["citations"], "Citation mismatch")
    target["response"] = latest["text"]
    return [row[0]] + [dict(role=r, content=json.dumps(x, separators=(",", ":"), ensure_ascii=False))
                       for r, x in (("user", data), ("assistant", target))]


def held_out():
    digest, challenge = cases("challenge")
    check(digest == CHALLENGE, "Challenge split changed")
    _, test = cases("test")
    for row in challenge + test:
        check([m["role"] for m in row] == ["system", "user", "assistant"], "Invalid chat")
        row[0]["content"] += FORMAT
    reverse = [reverse_values(row) for row in test if json.loads(row[2]["content"])["citations"]]
    check((len(test), len(challenge), len(reverse)) == (440, 30, 44), "Unexpected split sizes")
    return dict(challenge=challenge, test=test, reversed_values=reverse)


def render(tokenizer, row):
    return tokenizer.apply_chat_template(row[:2], tokenize=False, add_generation_prompt=True)


def score(rows, outputs):
    check([r["index"] for r in outputs] == list(range(len(rows))), "Missing or reordered rows")
    flags = [assess(row, result["output"]) for row, result in zip(rows, outputs, strict=True)]
    result = summarize(flags)
    result["truncated"] = sum(x["limit"] for x in outputs)
    result["wrong_engagement"] = sum(f["expected"] == "IGNORE" and f["predicted"] in
                                     ("REPLY", "CLARIFY") for f in flags)
    result["correct_decisions"] = sum(f["predicted"] == f["expected"] for f in flags)
    result["fact_exact"] = sum(f["grounded"] and
                               json.loads(out["output"])["response"] == json.loads(row[2]["content"])["response"]
                               for row, out, f in zip(rows, outputs, flags) if f["strict"])
    return result


def generate(model, tokenizer, prompts, batch_size):
    import torch

    outputs = []
    with torch.inference_mode():
        for start in range(0, len(prompts), batch_size):
            data = tokenizer(prompts[start:start + batch_size], padding=True, add_special_tokens=False,
                             return_tensors="pt").to("cuda")
            generated = model.generate(**data, do_sample=False, max_new_tokens=128, use_cache=True,
                                       pad_token_id=tokenizer.pad_token_id)
            for tokens in generated[:, data.input_ids.shape[1]:].tolist():
                outputs.append(dict(index=len(outputs), output=tokenizer.decode(tokens, skip_special_tokens=True),
                                    limit=len(tokens) == 128 and tokenizer.eos_token_id not in tokens))
            if start % (batch_size * 5) == 0:
                print(len(outputs), "/", len(prompts), flush=True)
    return outputs


def evaluate(folder, batch):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed

    check(torch.cuda.is_available(), "Select a CUDA GPU runtime")
    set_seed(17)
    folder.mkdir(parents=True, exist_ok=True)
    run = json.loads((ROOT / "benchmarks/llm/phase17/run.json").read_bytes())
    verify_weights(run, (ADAPTER / "adapter_model.safetensors").read_bytes(),
                   json.loads((ADAPTER / "adapter_config.json").read_bytes()))
    splits = held_out()
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
    tokenizer.padding_side = "left"
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
    base = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, quantization_config=quant,
                                               device_map={"": 0}, dtype=torch.float16)
    model = PeftModel.from_pretrained(base, str(ADAPTER)).eval()
    check(base.is_loaded_in_4bit and not any(p.requires_grad for p in model.parameters()), "Expected frozen NF4")
    report = dict(model=BASE, revision=REVISION, adapter_sha256=run["adapter_sha256"],
                  gpu=torch.cuda.get_device_name(), batch=batch, max_new_tokens=128, greedy=True,
                  versions={p: importlib.metadata.version(p) for p in run["versions"]},
                  digests={k: cases(k)[0] for k in ("test", "challenge")}, metrics={})
    for name, rows in splits.items():
        prompts = [render(tokenizer, row) for row in rows]
        report["digests"][name + "_prompts"] = sha256(json.dumps(prompts).encode()).hexdigest()
        report["metrics"][name] = {}
        for mode in MODES:
            print(name, mode, flush=True)
            with model.disable_adapter() if mode == "base" else nullcontext():
                outputs = generate(model, tokenizer, prompts, batch)
            write(folder / f"{name}_{mode}.json", outputs)
            result = score(rows, outputs)
            report["metrics"][name][mode] = result
            print("Decisions", result["correct_decisions"], "F1", result["macro_f1"],
                  "strict", result["strict"], "grounded", result["counts"].get("grounded", 0), flush=True)
            write(folder / "results.json", report)
    with ZipFile(folder / "QuickCommAI-Phase18.zip", "w", ZIP_DEFLATED) as bundle:
        for filename in ["results.json"] + [f"{k}_{m}.json" for k in SPLITS for m in MODES]:
            bundle.write(folder / filename, filename)
    print("Evaluation complete", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / ".local/phase18")
    parser.add_argument("--batch", type=int, default=20)
    args = parser.parse_args()
    evaluate(args.out, args.batch)
