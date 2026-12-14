# Phase 19 | Generalization and report accuracy

[Open the five-cell notebook in Google Colab](https://colab.research.google.com/github/hemantjawale/QuickCommAI/blob/main/notebooks/QuickCommAI_Phase19.ipynb)

The [verified run and comparison](../../../benchmarks/llm/phase19) are available. The deployed app and original adapter stay unchanged.

## What changed

We add synthetic examples to the original development data. A supported request may come without a location or number. For example, a request to set up scan-to-pay can go to a payments provider and an unrelated company. Only the provider should respond. We also include closed tenders, announcements, demands for unauthorized commitments and future forecasts.

| Split | Original | Added | Total |
| --- | ---: | ---: | ---: |
| Training | 2,420 | 836 | 3,256 |
| Validation | 440 | 209 | 649 |

The [generator](../../../scripts/build_phase19.py) uses 11 capabilities, separate validation phrasing and 44 training combinations of capability and alias. Each combination includes four report examples covering both record orders and both directions of change. Numerical values and opaque source IDs are synthetic. The wording still follows templates and the companies are familiar. This does not establish performance on real customers or unseen industries.

The [trainer](../../../scripts/train_qlora.py) initializes a separate rank-8 QLoRA adapter on the same frozen Qwen2.5-1.5B-Instruct revision as Phase 17. Two epochs use NF4, FP16 compute, learning rate 0.0002 and effective batch 16. A 60-example validation probe checks the output format. The best epoch is chosen using loss on all 649 validation examples.

## Run it yourself

1. Open the notebook above. Use a fresh free session. Choose **Runtime > Change runtime type > T4 GPU > Save**. If the free allocation is unavailable, try later.
2. Run cells 1 and 2. Check that a GPU name and **3256 training 649 validation** appear. The checkout pins the training revision. No API key or database is needed.
3. Run cell 3 once. Wait for **Saved and verified** and the best epoch. For a backup, download `Phase19-training-backup.zip` from the Colab Files panel before starting evaluation. Temporary files disappear when the runtime is released.
4. Run cell 4. This loads both saved adapters and compares them on identical prompts, with greedy decoding and a 128-token limit. Expect 48 fresh cases, 30 challenge cases, 440 previous tests and 44 swapped-value checks per adapter.
5. Run cell 5. Save **QuickCommAI-Phase19.zip** in the project root without extracting it. If needed, open **Files > phase19** and download it manually. Verify locally with the command below. Disconnect the GPU after checking the download.

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_phase19 --verify QuickCommAI-Phase19.zip
```

For a training memory error, use a fresh runtime and set batch to 2 and accumulation to 8 in cell 3. Keep the effective batch at 16. A failed training directory is never overwritten. For an evaluation memory error, lower the batch in cell 4 to 8 and rerun only cells 4 and 5 in the same session. If the runtime was lost after training, run cells 1 and 2 on a fresh GPU, upload your own training backup, and extract it into `/content/phase19` before running cells 4 and 5.

## Read the results

[Fresh evaluation](../../../scripts/phase19_review.py) covers 12 concrete requests paired with 12 unsuitable recipients, six ambiguous messages, six messages requiring silence, eight report answers and four missing or future-only reports. The other splits test for regressions. Keep their results separate. Both models use the same instructions. Check direct replies, macro F1, unwanted engagement and quote accuracy together.

The offline quote check only accepts a strict reply that copies the latest eligible record verbatim with its exact ID. It rejects ambiguous dates, duplicate IDs and missing evidence. It assumes the records refer to a single relevant metric. It can reject accurate paraphrases and cannot verify the underlying source. It does not run in production. Raw model decisions remain in the scores even when a quote fails review.

The ZIP contains weights, adapter configuration, training and validation metrics, raw predictions and the comparison report. The [CPU verifier](../../../scripts/compare_phase19.py) checks hashes, tensor contents, prompt digests and scores. Review the errors before any decision to deploy.
