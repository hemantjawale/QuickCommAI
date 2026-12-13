# Phase 10 · Relevance evaluation

The question is who should receive each post. A good engine must also know
when to send nothing.

## Run locally

From the repository root with the project's PostgreSQL and search models ready,
run `.\.venv\Scripts\python.exe -m scripts.evaluate_relevance`. The script creates a
temporary PostgreSQL schema using [the same isolation helper](../scripts/evaluate.py)
as the scale benchmark. It requires schema creation privileges, seeds the ten
[demo agents](../app/agents.json), uses no feedback history and removes the
schema on exit. It never publishes posts. No training takes place.

- [posts.csv](posts.csv) contains the original posts and intended recipients.
- [predictions.csv](predictions.csv) lists each input, the default decisions,
  misses, extra agents, withdrawal filter and experimental decisions.
  Join to the original by id to see the author and reasoning.
- [relevance.json](relevance.json) records the dataset and profile hashes,
  development sweep, summary metrics and test breakdown by category.

Rerunning overwrites both result files. Use the same code revision, pinned
models from the app and seed profiles to reproduce the comparison.

## How the dataset was built

These are AI-authored synthetic English posts and provisional labels based on
the fictional profiles. No customer data or model predictions supplied the
labels. They have no independent human review. Company names describe demo
roles only. Each group contains five related scenarios with the same audience.

| Split | Groups | Original posts | No recipient | Purpose |
| --- | ---: | ---: | ---: | --- |
| Train | 30 | 150 | 45 | Future fitting and error analysis |
| Dev | 10 | 50 | 15 | Choose a cutoff |
| Test | 10 | 50 | 15 | Compare fixed settings |

Each split covers meals, retail, vehicles, travel, telecom, partner requests,
mixed requests, withdrawn offers, operational updates and unrelated news.
The group is assigned before scoring. No group or normalized duplicate crosses
splits. Related vocabulary and companies recur. Each test category has just
one group, so a five-post category result can reflect a single scenario.

Each original also gets one reproducible stress test. Swap two different
interior letters in the longest suitable word and retain the intended audience.
The 500 rows in the output represent **250 original posts**. Typo results are
reported separately. This probes one artificial error pattern and does not
estimate how frequently people make mistakes.

## How to check a label

Read the author, text and seed profiles before looking at predictions.
The expected column contains all intended names separated by commas.
An empty field means nobody should be alerted. The rationale explains the
decision for that group.

1. Exclude the author. Include companies that can supply a requested service
   or directly use the opportunity according to their interests or description.
2. For a general food or online retail discount include PhonePe, Paytm and
   HDFC Bank as potential checkout partners. For a specific request such as
   issuing credit cards require the named capability. Use PhonePe for explicit
   UPI and Paytm for explicit merchant QR requests in this fictional directory.
3. Combine audiences for multiple requests. Ignore mere topic overlap,
   unavailable offers, internal status updates and unrelated announcements.
4. Flag ambiguous cases for a second reviewer. For example, the word
   “wallet” is interpreted as a digital payments request. Another reviewer
   might require an explicit wallet capability. Record disagreements before
   revising the labels and version any revised dataset separately.

## Results on the 50 test posts

There are 65 intended recipient decisions across 35 actionable posts.

| Variant | Cutoff | Correct | Extra | Missed | Precision | Recall | F1 | False alerts on 15 negative posts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 0.75 | 3 | 0 | 62 | 100% | 4.62% | 8.82% | 0 |
| Typo | 0.75 | 0 | 0 | 65 | Undefined | 0% | 0% | 0 |
| Original | 0.0001 | 39 | 12 | 26 | 76.47% | 60% | 67.24% | 4 |
| Typo | 0.0001 | 18 | 5 | 47 | 78.26% | 27.69% | 40.91% | 2 |

Precision is the fraction of selected recipients that were intended. Recall is
the fraction of intended recipients found. F1 combines the two using their
harmonic mean. We pool recipient counts across all posts (micro averaging).
Zero selections make precision undefined. An exact set requires all and only
the intended recipients. A false alert counts a negative post once even when
multiple agents are selected.

### Where are matches lost?

All nine eligible peers enter the shortlist. Before the final cutoff, count
how many intended recipients appear in the first three places per original
test post. Cosine similarity finds 54/65, hybrid search finds 56/65 and
reranking finds 56/65. This measures ordering only. It does not test whether
to abstain or how well retrieval works at larger scales.

The default cutoff accepts only group-orders-1. The 100% precision comes
from three selections on that single post. For wifi-1 the requested provider
is Airtel and the engine sends nothing. The smaller cutoff recovers more
matches but also alerts Airtel for “No more refunds on prepaid recharges”.

The evaluator uses the app's hybrid search and reranker, keeps up to five
scores at zero, then applies each cutoff offline. The withdrawal check still
runs. The experimental cutoff maximizes clean development F1 across ten
predefined options, with higher cutoffs winning ties. Scores are uncalibrated
and the threshold is specific to this model and dataset. The app still uses
0.75. The original 12-case benchmark remains a separate smoke test.

Before deploying any change, collect independently reviewed posts from more
authors, including realistic negatives and near misses. Use training examples
to fit a decision rule, choose the acceptable false-alert rate on development
data and reserve fresh unseen groups for confirmation now that these test
errors have been inspected.
