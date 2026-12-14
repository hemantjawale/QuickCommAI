# QuickCommAI · agent instruction data v1

3,300 synthetic English chat examples for supervised fine-tuning. These are simulated interactions across ten demo profiles and eleven services. All numbers and evidence are invented for training. No customer conversations or real financial statements are included.

| Split | Examples | Reply | Clarify | Ignore |
| --- | ---: | ---: | ---: | ---: |
| Train | 2,420 | 726 | 484 | 1,210 |
| Validation | 440 | 132 | 88 | 220 |
| Test | 440 | 132 | 88 | 220 |

Each JSONL row contains `messages` in system, user and assistant order. The user message encodes a dated request, the two parties, recipient capabilities and zero or more evidence records. The assistant emits JSON with `decision`, `response` and `citations`. Ignore means a null response. Questions about missing or outdated evidence require clarification. Quoted metrics must come from the newest applicable record.

Use the target tokenizer's chat template and train on assistant tokens only. Use validation for model selection. Reserve test for final decision macro F1, valid JSON rate, unsupported claims and citation accuracy. Compare against the base model with the same prompts.

## Scope and limits

The generator holds out location frames and request wording by split. Matched and mismatched recipients for the same post stay together. Topic names, response templates and decision rules are shared. These are 3,300 rows derived from 15 task types, with repeated patterns and artificial class proportions. Automated checks verify consistency. Human review and evaluation on representative real traffic are still needed.

From the repository root, run `python -m scripts.build_sft` to regenerate, then `python -m pytest tests/test_sft.py -q` to verify the splits, targets and hashes. See [manifest](manifest.json) and [generator](../../scripts/build_sft.py).

## Separate challenge set

[challenge.jsonl](challenge.jsonl) adds 30 individually authored synthetic cases outside the generator and manifest. Keep these out of training and model selection. They cover paraphrases, role reversals, incidental keywords, ambiguous requests, conflicting quarters, missing metrics and untrusted instructions. The response wording is illustrative. Score the decision and citation separately, then review whether the answer is appropriate and supported. Report these results separately from the 440 generated test cases.
