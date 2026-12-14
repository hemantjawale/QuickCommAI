"""Fine-tune Qwen on a free T4. Only the LoRA matrices are updated."""

import argparse
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import random
import shutil
import time

from scripts.qlora_data import collate, encode, examples, probe_indices
from scripts.score_baseline import assess, summarize
from scripts.run_baseline import DATA

BASE = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def probe(model, tokenizer, val, output):
    import torch

    model.eval()
    ids = probe_indices(val)
    records, checks = [], []
    tokenizer.padding_side = "left"
    with torch.inference_mode():
        for start in range(0, len(ids), 10):
            batch = ids[start:start + 10]
            prompts = [tokenizer.apply_chat_template(val[i][:2], tokenize=False,
                       add_generation_prompt=True) for i in batch]
            inputs = tokenizer(prompts, padding=True, add_special_tokens=False, return_tensors="pt").to("cuda")
            result = model.generate(**inputs, do_sample=False, max_new_tokens=128, use_cache=True,
                                    pad_token_id=tokenizer.pad_token_id)
            for i, tokens in zip(batch, result[:, inputs.input_ids.shape[1]:], strict=True):
                raw = tokenizer.decode(tokens, skip_special_tokens=True)
                records.append(dict(index=i, output=raw))
                checks.append(assess(val[i], raw))
    write(output, records)
    metrics = summarize(checks)
    print(output.name, "accuracy", metrics["accuracy"], "strict JSON contract", metrics["strict"], flush=True)
    return metrics


def development_data(phase19):
    # Add new examples without removing the original range of tasks.
    splits = {}
    hashes = {}
    for split in ("train", "validation"):
        splits[split] = examples(split)
        if phase19:
            splits[split].extend(examples(split, supplement=True))
        for prefix in (("", "phase19/") if phase19 else ("",)):
            name = prefix + split
            hashes[name] = hashlib.sha256((DATA / f"{name}.jsonl").read_bytes()).hexdigest()
    return splits["train"], splits["validation"], hashes


def train(args):
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed

    if not torch.cuda.is_available():
        raise RuntimeError("Choose a CUDA GPU runtime. No CPU or paid fallback.")
    set_seed(17)
    out = args.out or Path(".local/phase19" if args.phase19 else ".local/phase17")
    if args.phase19 and out.exists() and any(out.iterdir()):
        raise ValueError("Choose an empty output folder to preserve earlier checkpoints")
    out.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
    train_rows, val, hashes = development_data(args.phase19)
    encoded = [encode(tokenizer, row) for row in train_rows]
    valid = [encode(tokenizer, row) for row in val]
    print("Prepared", len(encoded), "train and", len(valid), "validation. Longest row",
          max(len(row[0]) for row in encoded + valid), flush=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
    base = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, quantization_config=quant,
                                               device_map={"": 0}, dtype=torch.float16)
    if not base.is_loaded_in_4bit:
        raise RuntimeError("Expected a 4-bit model")
    base.requires_grad_(False)
    base.config.use_cache = False
    config = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, bias="none",
                        task_type="CAUSAL_LM", target_modules=MODULES)
    model = get_peft_model(base, config)
    params = []
    for name, param in model.named_parameters():
        if param.requires_grad:
            if "lora_" not in name:
                raise RuntimeError(f"Unexpected trainable parameter {name}")
            param.data = param.data.float()
            params.append(param)
    if not params:
        raise RuntimeError("No adapters attached")
    report = dict(model=BASE, revision=REVISION, gpu=torch.cuda.get_device_name(),
                  quantization="NF4 double quantization, FP16 compute", rank=8, alpha=16,
                  modules=MODULES, dropout=0.05, seed=17, batch=args.batch, accumulation=args.accum,
                  train_rows=len(encoded), validation_rows=len(valid), epochs=args.epochs,
                  trainable=sum(p.numel() for p in params), learning_rate=0.0002,
                  versions={p: importlib.metadata.version(p) for p in
                            ["torch", "transformers", "bitsandbytes", "peft", "accelerate"]},
                  datasets=hashes, phase=19 if args.phase19 else 17)
    print("Trainable adapter parameters", report["trainable"], flush=True)

    def loss(batch):
        # Only project hidden states that precede an assistant token. This avoids
        # allocating a large vocabulary distribution for every prompt token.
        data = {k: torch.tensor(v, device="cuda") for k, v in collate(batch, tokenizer.pad_token_id).items()}
        labels = data.pop("labels")[:, 1:]
        keep = labels != -100
        with torch.autocast("cuda", dtype=torch.float16):
            hidden = base.model(**data, use_cache=False).last_hidden_state[:, :-1]
            logits = base.get_output_embeddings()(hidden[keep])
            return torch.nn.functional.cross_entropy(logits.float(), labels[keep]), keep.sum().item()

    @torch.no_grad()
    def validation():
        model.eval()
        total, tokens = 0, 0
        for start in range(0, len(valid), args.batch):
            value, n = loss(valid[start:start + args.batch])
            total += value.item() * n
            tokens += n
        return total / tokens

    # The freshly initialized adapter has zero output. Disable it explicitly for the control.
    with model.disable_adapter():
        report["base"] = probe(model, tokenizer, val, out / "before.json")
        report["base_loss"] = validation()
    write(out / "run.json", report)
    optimizer = torch.optim.AdamW(params, lr=report["learning_rate"], weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", init_scale=1024)
    effective = args.batch * args.accum
    updates = math.ceil(len(encoded) / effective) * args.epochs
    warmup = max(1, round(.05 * updates))
    step, best = 0, float("inf")
    history = []
    for epoch in range(1, args.epochs + 1):
        model.train()
        order = list(range(len(encoded)))
        random.Random(17 + epoch).shuffle(order)
        started = time.monotonic()
        for offset in range(0, len(order), effective):
            indices = order[offset:offset + effective]
            optimizer.zero_grad(set_to_none=True)
            progress = max(0, step - warmup) / max(1, updates - warmup)
            rate = min(1, (step + 1) / warmup) * (.55 + .45 * math.cos(math.pi * progress))
            optimizer.param_groups[0]["lr"] = report["learning_rate"] * rate
            # Normalize by assistant tokens across the whole accumulated batch.
            count = sum(sum(y != -100 for y in encoded[i][1]) for i in indices)
            running = 0
            for start in range(0, len(indices), args.batch):
                batch = [encoded[i] for i in indices[start:start + args.batch]]
                value, n = loss(batch)
                scaled = value * (n / count)
                scaler.scale(scaled).backward()
                running += scaled.item()
            if not math.isfinite(running):
                raise ArithmeticError("Non-finite training loss")
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(optimizer)
            scaler.update()
            step += 1
            if step == 1 or step % 20 == 0:
                print(f"Step {step}/{updates} loss {running:.4f} GPU {torch.cuda.max_memory_allocated()/1e9:.1f} GB", flush=True)
        val_loss = validation()
        if not math.isfinite(val_loss):
            raise ArithmeticError("Non-finite validation loss")
        history.append(dict(epoch=epoch, step=step, validation_loss=val_loss,
                            seconds=round(time.monotonic() - started)))
        print("Checkpoint", history[-1], flush=True)
        model.save_pretrained(out / f"epoch-{epoch}", safe_serialization=True)
        if val_loss < best:
            best = val_loss
            report["best_epoch"] = epoch
            model.save_pretrained(out / "adapter", safe_serialization=True)
        report["history"] = history
        write(out / "run.json", report)
    # Reload the saved weights and evaluate using the same base and generation settings.
    del optimizer, params
    base = model.unload()
    model = PeftModel.from_pretrained(base, str(out / "adapter"))
    report["after"] = probe(model, tokenizer, val, out / "after.json")
    weights = out / "adapter" / "adapter_model.safetensors"
    report["adapter_sha256"] = hashlib.sha256(weights.read_bytes()).hexdigest()
    write(out / "run.json", report)
    shutil.make_archive(str(out / "quickcomm-adapter"), "zip", out / "adapter")
    print("Saved and verified", weights, report["adapter_sha256"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase19", action="store_true", help="Include the Phase 19 supplement")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--accum", type=int, default=4)
    parser.add_argument("--epochs", type=int, default=2)
    args = parser.parse_args()
    if min(args.batch, args.accum, args.epochs) < 1:
        parser.error("Batch, accumulation and epochs must be positive")
    train(args)
