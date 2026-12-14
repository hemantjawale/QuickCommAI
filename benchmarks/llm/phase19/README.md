# Phase 19 | What improved after the second QLoRA run?

**Use Phase 19 as the candidate for routing experiments. Keep automatic publication off.** The new adapter handled more direct requests and stopped engaging with posts that required silence. Report coverage and clarification accuracy declined. This experiment does not establish a general reduction in hallucinations.

## Paired comparison

The [comparison](comparison.json) covers 562 prompts per adapter, including 44 variants of existing questions. Both adapters used the same frozen Qwen2.5-1.5B-Instruct base, 4-bit NF4, greedy decoding, batches of 32 and a 128-token limit. Only the 48 fresh cases are new to this evaluation. All inputs are synthetic and the prompt supplies evidence directly. This measures how the model uses evidence, independent of retrieval.

| Measure | Phase 17 | Phase 19 |
| --- | ---: | ---: |
| Fresh decisions | 33/48 (68.8%) | 40/48 (83.3%) |
| Fresh direct requests answered | 2/12 | 8/12 |
| Fresh report answers with correct number and citation | 8/8 | 8/8 |
| Fresh reports reproduced verbatim | 2/8 | 0/8 |
| Earlier challenge decisions | 18/30 (60.0%) | 23/30 (76.7%) |
| Challenge report answers with correct number and citation | 1/2 | 0/2 |
| Earlier test decisions | 371/440 (84.3%) | 372/440 (84.5%) |
| Test macro F1 | 0.815 | 0.814 |
| Test posts that received unwanted engagement | 22/220 | 0/220 |
| Test clarification decisions correct | 88/88 | 59/88 |
| Test report answers with correct number and citation | 44/44 | 40/44 |
| Swapped-value report answers with correct number and citation | 44/44 | 41/44 |

## What changed

* **Fresh cases**. Seven decisions improved and none regressed. All eight remaining errors were IGNORE decisions, split evenly between concrete and ambiguous requests. For example, the [new adapter](fresh_phase19.json) correctly handled explicit UPI integration for PhonePe at index 2. It missed Swiggy's indirect request to add a scan option for Paytm at index 0. These 48 examples include paired recipients and repeated question formats, so the percentage does not predict live accuracy.
* **Earlier test**. The single additional correct decision hides 34 fixes and 33 regressions. All 220 posts requiring silence were ignored, but 29 requests needing clarification got a direct reply. An IGNORE response at [index 212](test_phase19.json) retained a citation, breaking the JSON contract. The other 439 outputs met it.
* **Report coverage**. At [challenge index 25](challenge_phase19.json), the new adapter asked for a report that was already in the prompt. The [old adapter](challenge_phase17.json) had given the stale figure of 104 instead of 41. At index 26, the new model ignored a question the old one answered correctly. The four missed test reports were indices 69, 113, 212 and 341. Three were ignored and one received a clarification request.
* **Paraphrases**. At fresh index 36 the source said “92 outlets accepted QR payments.” The new reply said “The number of outlets that accepted QR payments was 92.” Manual review of indices 36–39 and 42–45 confirmed the eight values, metrics and citations. The [exact quote check](../../../scripts/phase19_review.py) rejected all eight paraphrases. A blocked quote alone does not prove a hallucination. When verbatim evidence is required, render the verified source sentence directly.

## Verify without training

The [training record](run.json) selected epoch one using validation loss. The 60-row validation probe was used for development. The paired scores above come from separate evaluation prompts. The [notebook](../../../notebooks/QuickCommAI_Phase19.ipynb) pins the training code. To recompute the archived metrics and check both adapters, run from the repository root

```powershell
python -m pytest tests/test_phase19.py -q
```

The CPU check validates the stored weights, dataset and prompt hashes, validation probes and all 1,124 saved comparison outputs. It does not rerun GPU generation. Prediction indices start at zero.
