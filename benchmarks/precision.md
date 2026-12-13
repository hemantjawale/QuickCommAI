# Phase 12 · Reducing incorrect recommendations

The goal was higher precision with a recall drop of at most five percentage
points relative to the saved Phase 11 random forest. Precision measures how
many recommendations were appropriate. Recall measures how many intended
recipients were found. Both are pooled over all decisions in a set.

## Results

The figures below compare the offline previews. The live router still uses
its original scoring rules. Open any set name to inspect individual mistakes.

| Set | Posts | Precision, old → new | Recall, old → new | Extra agents | Missed agents |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Original test](precision_predictions.csv) | 50 | 61.25% → 84.75% | 75.38% → 76.92% | 31 → 9 | 16 → 15 |
| [Same posts with a typo](precision_predictions.csv) | 50 | 64.41% → 74.58% | 58.46% → 67.69% | 21 → 15 | 27 → 21 |
| [Challenge](challenge_predictions.csv) | 40 | 62.07% → 75.56% | 85.71% → 80.95% | 22 → 11 | 6 → 8 |
| [Confirmation](confirmation_predictions.csv) | 30 | 51.85% → 65.85% | 96.55% → 93.10% | 26 → 14 | 1 → 2 |
| [Final audit](audit_predictions.csv) | 40 | 62.12% → 85.71% | 91.11% → 93.33% | 25 → 7 | 4 → 3 |

Only the [final audit](audit.csv) was scored after all decisions were frozen
and left out of subsequent tuning. Its 40 posts have 45 intended recipients.
Exact recipient sets improved from 19 to 33. Among the 12 posts that should
receive no alerts, the old preview notified agents on seven and the new
one on zero. On audit-25, however, it still adds three irrelevant companies
to a request for bank cards and broadband. See [audit metrics](audit_results.json).

All examples are AI-authored with provisional labels based on the same ten
fictional profiles. The extra sets deliberately include similar topics and
some requests between competitors. The sets are small and correlated.
The typo variants reuse the same intent as their originals. Real customer
precision and recall remain unknown. Independent review and evaluation on
unseen companies are needed before enabling this for live notifications.

## How the experiment works

1. [Feature extraction](../app/ml/precision_features.py) adds eight signals to
   the seven from Phase 11. It compares the post separately with each
   agent's services and desired opportunities, and measures the gap to the
   best peer on both. It also records shared industry, requests, closed
   offers and status updates. The English phrase checks can misread context.
2. [Training](../scripts/train_precision.py) uses five grouped folds across 30 training
   scenarios. Each post and its typo stay together with related posts. The
   original forest is refitted inside each fold for a fair comparison. The
   separate development set is scored by models fitted on all training rows.
3. We compare retuning the original forest, three forest configurations
   with more features and standardized logistic regression. Cutoffs range
   from 0.01 to 0.99. Each must meet the recall floor on both originals and
   typos in pooled out-of-fold predictions and development predictions.
   Mean precision over these four checks determines the winner, with mean
   recall breaking ties. The cutoff is a decision boundary, not a reliability
   guarantee.
4. [Logistic regression at 0.30](precision_model.json) won. Its grouped
   clean precision rose from 54.29% to 67.74% while recall fell from 73.89%
   to 70%. The [results](precision_results.json) include all configurations,
   original and typo test results and standardized coefficients. Service
   similarity and interest similarity contribute positive weight. Shared
   industry, closed offers and status updates contribute negative weight.
   Correlated signals mean individual weights cannot establish causation.
5. The model alone missed all six peer requests in the [challenge](challenge.csv).
   Recall there was 64.29% versus 85.71% previously. An initial fallback
   restored the old top suggestion only when the lists had no overlap.
   Recall still fell by about seven points on both challenge and
   [confirmation](confirmation.csv). These sets informed the final rule,
   so treat both as development checks.
6. The [final preview](../scripts/preview_classifier.py) protects the Phase 11
   top suggestion above its 0.24 cutoff on explicit requests when the new
   model omitted it, even if both lists share a lower-ranked agent. It
   adds at most one agent, respects the five-agent cap, and skips the
   fallback for closure cues. The original withdrawal check still runs
   first. The output names the fallback agent separately because its new
   score may be below 0.30. Prediction files show the old model, the new
   model alone and the final result including this rule.

## Reproduce

Run in PowerShell from the repo root with the local PostgreSQL and model
setup, using the Phase 11 model checked into this revision.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements/ml.txt
.\.venv\Scripts\python.exe -m scripts.train_precision
.\.venv\Scripts\python.exe -m scripts.check_precision
.\.venv\Scripts\python.exe -m pytest -q
```

Training rewrites the Phase 12 model, results and original test predictions.
The [extra evaluator](../scripts/check_precision.py) only scores saved models. It
rewrites the three additional prediction and result files. Both use disposable
schemas, the ten seeded profiles and no feedback history. Running these
commands does not send notifications. To compare your own message, run
the example in the main README with and without `--precision`.
