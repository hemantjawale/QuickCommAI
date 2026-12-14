# Phase 18 | Can the adapter reply unattended?

**Keep human review.** The adapter reliably emits structured JSON, but it can miss a clear request or cite the correct report while repeating an older figure. The live application does not use this adapter.

## Paired comparison

Both runs used Qwen2.5-1.5B-Instruct on one Tesla T4, NF4 double quantization, FP16 compute, greedy decoding, batches of 40 and a 128-token output limit. We toggled the [Phase 17 adapter](../../../models/quickcomm-qlora) on the same frozen model. Each prompt contained only the system and user messages. These synthetic cases were held out of training and checkpoint selection. Phase 16 had already evaluated the base model on them under different settings.

| Metric | Test base | Test adapter | Challenge base | Challenge adapter |
| --- | ---: | ---: | ---: | ---: |
| Correct decision | 117/440 | 371/440 | 13/30 | 18/30 |
| Accuracy | 26.6% | 84.3% | 43.3% | 60.0% |
| Macro F1 | 0.151 | 0.815 | 0.256 | 0.546 |
| Strict JSON contract | 0/440 | 440/440 | 0/30 | 30/30 |
| Engaged when instructed to ignore | 183/220 | 22/220 | 9/11 | 0/11 |
| Correct reply decision, citation and numbers | 1/44 | 44/44 | 0/2 | 1/2 |
| Rows with invented citation IDs | 238 | 0 | 12 | 0 |

The [scorer](../../../scripts/score_baseline.py) allows a Markdown fence when extracting a decision. Strict JSON disallows fences and enforces field types. Missing decisions count as errors. The citation and number check accepts a valid object inside a fence and does not judge every word. The model receives evidence directly, so this experiment does not measure retrieval quality.

## Where the adapter fails

* **Test**. Of 132 requests requiring a reply, 47 received clarification questions. All 88 clarification decisions were correct. Of 220 posts requiring silence, 12 requests for free commitments triggered questions and 10 milestone announcements triggered replies.
* **Challenge**. All 11 ordinary requests requiring a reply were missed. Eight received questions and three were ignored. One of six clarification cases was ignored. The two report questions were the only correct reply decisions. This small set probes unfamiliar wording and does not estimate production accuracy.
* **Wrong figure with a valid citation**. In [challenge index 25](../../../datasets/agent_sft/challenge.jsonl#L26), Swiggy asked Paytm about trial merchants. The [adapter](challenge_adapter.json) cited June but returned March's 104 instead of June's 41. Both numbers appeared in the prompt, so the unsupported-number flag missed the error. Validate figures against the specific cited record before publishing.
* **Swapped figures**. All 44 generated report questions had a smaller number in the newer report. We swapped only the values and updated the references. The adapter reproduced the exact newer sentence and citation on 44/44 originals and 44/44 variants. The base passed the citation and number check on 1/44 variants. These are paired checks of the same templates, excluded from the main accuracy figures.

## Reproduce

[Open the Colab notebook](https://colab.research.google.com/github/hemantjawale/QuickCommAI/blob/main/notebooks/QuickCommAI_Evaluation.ipynb) on a fresh T4 runtime. The [evaluator](../../../scripts/evaluate_qlora.py) writes one file per split and model with zero-based indices. [Results](results.json) records hashes, package versions and confusion matrices. GPU and library differences can affect fresh generations. Treat all raw responses as untrusted model output.

To verify the archived predictions on CPU from the repository root, run

```powershell
python -m pytest tests/test_phase18.py tests/test_phase18_archive.py -q
```
