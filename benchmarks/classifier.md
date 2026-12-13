# Phase 11 · Learning which agents to notify

## Try it

Use the existing PostgreSQL and search model setup from the main README.
Run these commands from the repository root. Both commands that process
posts create a disposable schema, seed the ten demo companies and clean up
afterwards. They need permission to create schemas and never send alerts.

To score one post using the [saved model](classifier.json), supply a publisher
and a message. The preview only needs the app dependencies.

```powershell
.\.venv\Scripts\python.exe -m scripts.preview_classifier "Airtel" "Our first fitness tracker needs an ecommerce launch partner"
```

Flipkart scores about 0.55 and is the only agent above the selected cutoff
of 0.24. These scores are useful for ranking and have no guarantee of being
calibrated probabilities.

To retrain, install the additional ML dependency and run the trainer.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements/ml.txt
.\.venv\Scripts\python.exe -m scripts.train_classifier
.\.venv\Scripts\python.exe -m pytest -q
```

Retraining replaces the saved model, [results](classifier_results.json) and
[test predictions](classifier_predictions.csv). Match predictions to
[posts.csv](posts.csv) by id to examine a mistake. The results record input
hashes, library version, random seed and split metrics.

## What the model learns

One training example asks whether one agent should receive one post. The
publisher is excluded, leaving nine possible recipients. A relevant pair is
labelled 1 and every other pair is labelled 0. All 150 training originals and
their 150 typo variants go through the withdrawal check. Nine inputs are
blocked before classification. This leaves 291 × 9 = 2,619 training pairs,
including 360 positives and 2,259 negatives.

[Feature extraction](../app/ml/relevance_features.py) uses the existing search and
reranking models without feedback. Each candidate gets seven numbers.

1. Cosine similarity between the post and profile.
2. Number of shared word stems.
3. Bonus for a matching business rule.
4. Log of the cross-encoder's direct match score.
5. Log of the existing score after partner rules.
6. Similarity minus the best similarity for this post.
7. Log direct score minus the best log direct score for this post.

The logs spread out tiny scores. The gaps tell us how close each agent is
to the leader. Candidate names are used to look up labels and display results.
Names, group identifiers, text and labels never enter the seven input columns.
The pretrained language models stay fixed. We train the decision layer.

## How we chose the classifier

[Training code](../scripts/train_classifier.py) fits all three models on the training
split. Logistic regression uses standardization fitted on those same rows.
The tree has depth at most five. The forest averages 50 trees of depth at
most six. Random seed is 42.

For each classifier the script tries cutoffs from 0.01 to 0.99 in steps of
0.01 and keeps up to five recipients. It chooses the highest micro F1 on
the 50 original development posts, preferring fewer extras on ties. The
old engine uses the Phase 10 development grid for comparison.

| Method | Development cutoff | Development F1 |
| --- | ---: | ---: |
| Existing tuned engine | 0.0001 | 49.48% |
| Logistic regression | 0.17 | 62.16% |
| Decision tree | 0.19 | 63.01% |
| Random forest | 0.24 | 67.69% |

Only the winning classifier is evaluated on test. The saved forest stores
plain numeric splits and leaf scores. [Preview code](../scripts/preview_classifier.py)
walks each tree and averages its scores. The trainer checked this calculation
against scikit-learn on all 4,365 eligible pairs.

## Results and decision

Each test variant includes 50 posts, 65 intended recipients and 15 posts
where nobody should be notified. False alerts count how many of those 15
posts would notify at least one agent.

| Input | Method | Correct | Extra | Missed | Precision | Recall | F1 | False alerts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | Live cutoff | 3 | 0 | 62 | 100% | 4.62% | 8.82% | 0 |
| Original | Tuned cutoff | 39 | 12 | 26 | 76.47% | 60% | 67.24% | 4 |
| Original | Forest | 49 | 31 | 16 | 61.25% | 75.38% | 67.59% | 5 |
| Typo | Live cutoff | 0 | 0 | 65 | Undefined | 0% | 0% | 0 |
| Typo | Tuned cutoff | 18 | 5 | 47 | 78.26% | 27.69% | 40.91% | 2 |
| Typo | Forest | 38 | 21 | 27 | 64.41% | 58.46% | 61.29% | 3 |

Keep this experiment offline. Clean F1 improves by only 0.35 percentage
points over cutoff tuning. The forest gets the entire recipient set right
on 22 posts versus 26 for the tuned baseline. For example, on group-orders-1
it recommends Swiggy and misses HDFC Bank. Typo performance improves more,
but training and evaluation share the same artificial letter swap pattern.

The [dataset](README.md) has provisional synthetic labels, only ten test
scenario groups and the same companies across splits. Phase 10 already
examined these test cases. Treat this as a regression comparison. Before
deployment, set a false-alert budget and confirm performance on independently
reviewed examples from new scenarios and companies.
