# Phase 16 · Qwen response baseline

## Question

Can a general instruction-following model make the correct routing decision, produce a usable response and cite current evidence without task-specific fine-tuning? This experiment measures the response task. It does not score the live router, invoke RAG, publish posts or change the production models.

## Frozen protocol

- Use the [official Qwen2.5-1.5B-Instruct Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9). This is the upstream instruction-tuned model before QuickCommAI training. The raw weights stay under the ignored local folder. Windows CPU inference uses llama.cpp b13171, four threads, 12 concurrent slots and a requested context of 640 tokens per slot (runtime rounded up to 768).
- Use the exact system and user turns from [agent_sft](../../datasets/agent_sft/README.md) in ChatML. Hold back the reference assistant turn. No examples, constrained decoding, retries for wrong answers or live retrieval. Greedy decoding, seed 15, 128 generated tokens maximum. The cap is part of the test. A cutoff may prevent an otherwise useful answer from parsing.
- Evaluate all 440 generated test cases and 30 independent challenge cases separately. Both sets are synthetic. A small number of wording families limits generalization. Keep these splits out of training and use validation for development. Any prompt changes should be reported as a separate experiment.
- Independently probe decision quality on a fixed validation sample of 30 per label (seed 16). Prefill `{"decision":"` and force the next output to one allowed label. This diagnostic cannot measure usable replies, citation fidelity or performance at the original class proportions.

## Reading the scores

Raw JSON validity requires a single JSON value, with no duplicate keys or non-finite constants. Strict compliance requires exactly decision, response and citations, a permitted label, nonempty reply text or null for IGNORE, and an array of evidence ID strings. IGNORE must have no citations. A second pass allows only a single surrounding Markdown fence. Prose labels never receive partial credit.

Decision accuracy and macro precision, recall and F1 use the second pass. INVALID adds a false negative to the gold class. Undefined class scores use zero. Strict compliance plus a correct decision is the more demanding end-to-end format check. Neither check verifies the meaning of the response.

Citation recall requires an exact ID list for each citation-required example. Citation precision divides these hits by parsed outputs with a nonempty citation list. The stricter grounding check also requires a usable REPLY and exactly the expected set of numbers. This conservative rule can reject a correct sentence with an extra date. It cannot verify units or reasoning.

The invented-ID and unsupported-number rates divide flagged outputs by all rows. They inspect only parsed fields. An ID found only in an old record is real but can still be the wrong citation. Numeric flags check for numbers absent from the post, date and all evidence. These checks are lower-coverage diagnostics. A malformed or truncated answer can hide unsupported claims.

## Reproduce on Windows

Use the project's Python environment. Run from the repository root.

```powershell
python -m scripts.setup_llm
python -m scripts.run_baseline
python -m scripts.score_baseline
python -m scripts.check_decisions
python -m pytest tests/test_llm_baseline.py tests/test_baseline_runner.py -q
```

The setup command installs the pinned local runtime and demo model. The runner separately downloads and verifies the 1.5B model. Each split writes a metadata file and zero-based JSONL predictions in completion order under `.local/baseline/`. Repeating the command resumes an interrupted run. Match by index, never by line order. The scorer rejects partial results and duplicate indices. Parallel CPU inference may produce small differences across runs.

For a future merged Qwen adapter exported to the same quantization, use a different output directory.

```powershell
python -m scripts.run_baseline --model .local/tuned.gguf --out .local/tuned-eval
python -m scripts.score_baseline --folder .local/tuned-eval
```
