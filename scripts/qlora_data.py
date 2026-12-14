"""Prepare only the development splits. The baseline test files stay sealed."""

from hashlib import sha256
import json
from random import Random

from scripts.run_baseline import DATA

# State the enum explicitly. Phase 16 frequently returned prose in this field.
FORMAT = (
    ' Output exactly one JSON object without Markdown. The only valid decision values are '
    '"REPLY", "CLARIFY" and "IGNORE". Use this schema: {"decision":"IGNORE","response":null,'
    '"citations":[]}. For REPLY or CLARIFY use a nonempty response string. '
    'Citations are a list of ID strings. Compare period_end dates, not the size or order of numbers.'
)


def examples(split, *, supplement=False):
    if split not in ("train", "validation"):
        raise ValueError("Only training and validation are permitted")
    folder = DATA / "phase19" if supplement else DATA
    data = (folder / f"{split}.jsonl").read_bytes()
    manifest = json.loads((folder / "manifest.json").read_bytes())[split]
    if sha256(data).hexdigest() != manifest["sha256"]:
        raise ValueError(f"Unexpected {split} data")
    rows = [json.loads(line)["messages"] for line in data.splitlines()]
    if len(rows) != manifest["rows"]:
        raise ValueError("Incomplete dataset")
    for system, user, answer in rows:
        if [x["role"] for x in [system, user, answer]] != ["system", "user", "assistant"]:
            raise ValueError("Unexpected conversation")
        system["content"] += FORMAT
        request = json.loads(user["content"])
        target = json.loads(answer["content"])
        if target["citations"]:
            latest = max((e for e in request["evidence"] if e["period_end"] <= request["as_of"]),
                         key=lambda e: e["period_end"])
            if target["citations"] != [latest["id"]] or target["response"] != latest["text"]:
                raise ValueError("Incorrect evidence target")
    return rows


def encode(tokenizer, messages):
    # The prompt is visible to the model but has no training loss.
    prefix = tokenizer.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True)
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    tokens = tokenizer.encode(text, add_special_tokens=False)
    prompt = tokenizer.encode(prefix, add_special_tokens=False)
    if tokens[:len(prompt)] != prompt or len(tokens) > 512:
        raise ValueError("Token boundary mismatch or oversized row. Never truncate the answer.")
    if tokenizer.eos_token_id not in tokens[len(prompt):]:
        raise ValueError("Missing assistant end token")
    return tokens, [-100] * len(prompt) + tokens[len(prompt):]


def collate(rows, pad):
    # Right padding is excluded from attention and loss.
    width = max(len(ids) for ids, _ in rows)
    batch = {"input_ids": [], "attention_mask": [], "labels": []}
    for ids, labels in rows:
        n = width - len(ids)
        batch["input_ids"].append(ids + [pad] * n)
        batch["attention_mask"].append([1] * len(ids) + [0] * n)
        batch["labels"].append(labels + [-100] * n)
    return batch


def probe_indices(rows):
    # Fixed random validation sample. Keep it identical before and after tuning.
    return sorted(Random(17).sample(range(len(rows)), 60))
