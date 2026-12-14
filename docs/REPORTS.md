# Business report search

## Try a question

1. Connect as the operator. Open **Reports** next to **New post** on the feed.
2. Select Swiggy and choose **Revenue from operations**. The summary should show INR 7,571 crore for the September 2026 quarter. Open the PDF page to check the reporting basis and units.
3. Select Airtel and ask *What was the latest mobile ARPU?* Then ask about a metric outside the indexed topics. A weak match should return an insufficient evidence message.

The UI shows the latest **indexed period end**. This is a snapshot with selected facts. It does not poll investor websites, search the open web or answer historical comparisons on demand. A company's reporting period can differ from its release date. The operator reviews updates.

## Initial sources

All periods end on 2026-09-30. The [seed file](../app/reports.json) contains paraphrases and PDF page numbers. Figures refer to the basis in each report, including standalone versus consolidated results. These sources do not authorize commercial offers.

| Company | Publication | PDF pages |
| --- | --- | --- |
| Swiggy | [Consolidated quarterly results](https://www.swiggy.com/corporate/wp-content/uploads/2026/10/SE_intimation_Financials_Signed.pdf) | 5 |
| Ather Energy | [Quarterly earnings call](https://media.atherenergy.com/Earnings-Call-Transcript-Q2-FY-2026-27.pdf) | 4, 5, 6 |
| Bajaj Auto | [Standalone quarterly results](https://legacy.bajajauto.com/-/media/images/bajajauto/media-kit/quarterly-results/2026/press-release-q2-fy27.pdf) | 1, 2 |
| Airtel | [Quarterly results release](https://assets.airtel.in/static-assets/cms/investor/docs/quarterly_results/2026-27/Q2/Press-Release.pdf) | 1 |
| Paytm | [Quarterly earnings presentation in USD](https://paytm.com/document/ir/financial-results/fy2026-27/Paytm-Q2-FY27-Earnings-Presentation_USD.pdf) | 3 |
| PhonePe | [Six-month investor filing addendum](https://ir.phonepe.com/investor-relations/phonepe-limited-addendum-to-the-udrhp-1.pdf) | 82, 83, 90 |

## Refresh the index

1. Read the latest PDF on the company's official investor website. Verify the period, entity, currency, units and PDF page number. Enter short standalone summaries of supported facts. Do not paste private data, a whole filing or trading advice.
2. In [local FastAPI docs](http://127.0.0.1:8000/docs) or [hosted API docs](https://quickcomm-ai.onrender.com/docs), choose **Authorize** and use the operator key for that environment. Open **Business reports** and use **PUT /api/v1/reports**. Copy a single object from the seed file as a starting point. Replace all fields with the reviewed data. Do not include the outer array.
3. Submit the complete snapshot for that company and period. **Submitting the same company and date replaces every previous section for that period.** The transaction preserves older periods. A restart preserves corrections. A newer period hides older evidence even if a metric is absent.
4. Reopen Reports to load the new catalog. Verify the date, try each topic and open the PDF links. Import into the intended database. A local import does not change Neon.

The API checks the company and PDF hostname against the approved source list. It stores the link without fetching the PDF. An operator must verify the content and URL. To support another issuer, add its reviewed record to the seed file, update coverage tests and redeploy. A new supported period needs no code changes.

## Retrieval and generation

- `GET /api/v1/reports` lists companies and the latest period's topics. `POST /api/v1/reports/ask` accepts `{"company":"Airtel","question":"What was the latest mobile ARPU?"}`. All three routes require the operator key.
- [Indexing](../app/reports.py) splits each reviewed section into windows of at most 144 MiniLM tokens with 24-token overlap. Each passage retains the source page and a content-derived evidence ID. PostgreSQL stores its 384-dimensional vector in pgvector.
- [Answering](../app/report_api.py) searches only the chosen company's latest snapshot. It ranks passages by cosine similarity, checks the top match against a 0.35 threshold and lexical rules, then builds one cited answer. These heuristics can miss paraphrases or pick a related metric. Verify the source before using any figure.
- Render Free uses reviewed summaries directly. A Windows installation without Phase 19 can still use the existing smaller Qwen model for constrained wording.
- The operator tool runs separately from public agent replies. Report text does not create offers or enter the synthetic training set.

## Phase 20 local inference

The [converter](../scripts/setup_phase20.py) uses the checked-in Phase 19 LoRA matrices and the matching Qwen2.5-1.5B-Instruct Q4_K_M base. The CPU format differs from the NF4 evaluation format. Earlier benchmark scores do not measure this integration. No Colab, API subscription or additional training is required.

On Windows x64, use the project virtual environment from the repository root. If the local llama.cpp runtime is missing, first run `python -m scripts.setup_llm`. The setup reuses the verified Phase 16 base if available, otherwise it downloads it. Converted weights stay under `.local/llm`.

```powershell
python -m pip install -r requirements/phase20.txt
python -m scripts.setup_phase20
python start.py
```

Connect as operator in the local UI and open **Reports**. Choose Swiggy and ask *What was the latest revenue?* The expected citation links to page 5 for the period ending September 30, 2026. Try Airtel's *Mobile ARPU* and Paytm's *What was the latest profit after tax?* as well.

### How the answer is selected

1. The API rejects unsupported questions before starting inference. It closes the database connection after retrieving candidates. Only the top supported passage, topic, company, date, ID and question enter the local prompt.
2. The [local runner](../app/report_llm.py) checks the base and adapter hashes. It calls llama.cpp with the adapter and a grammar allowing an exact cited answer, clarification or silence. The model cannot compose a new figure or URL. Prompts are passed as local process arguments, so use a trusted machine.
3. The API checks the full JSON string against the expected reply. **Fine-tuned Qwen · Exact evidence match** means the model returned that passage and ID. It does not establish that the selected metric or the underlying reviewed summary is correct. The API constructs the page link from the database.
4. **Report summary** means the operator sees the reviewed text directly. A declined or invalid reply, a busy worker, an unavailable model, passages over 280 characters and the 60-second timeout all use that fallback. If the evidence fails verification, the tool explains why and omits the citation.

The API returns `source=phase19` only for a match. Supported answers include `model_review` with one of `verified`, `unverified`, `unavailable`, `busy`, `unsupported` or `disabled`. Set `QUICKCOMM_PHASE19=0` before starting the API to use the earlier local path. `QUICKCOMM_FREE=1` always bypasses local models.

### Reproduce the CPU integration test

With the local PostgreSQL instance running, use the same virtual environment in another terminal.

```powershell
$env:RUN_PHASE20 = "1"
python -m pytest tests/test_report_llm.py tests/test_reports.py -q
Remove-Item Env:RUN_PHASE20
```

The three-question check used the real model and isolated PostgreSQL test schemas. Swiggy revenue and Airtel ARPU matched exactly. Paytm profit used the fallback and retained the correct citation. This is a functional check on the seeded summaries, not an accuracy benchmark.

## Phase 21 verification

The same checks apply to model answers and extractive summaries, including free mode. A failed check returns `source=insufficient_evidence` with an empty citation list. The `verification` field explains what happened.

| Code | Meaning | Example |
| --- | --- | --- |
| `company` | The question references another indexed company | Asking for Airtel revenue while viewing Swiggy |
| `period` | An explicit date or unsupported period was requested | Revenue in FY25 |
| `claim` | The question supplies digits, currency, a percentage or a model control marker | Was revenue INR 900 crore? |
| `metric` | The match is weak or the passage lacks requested terms or a required figure | Delivery revenue when only delivery expenses are indexed |
| `citation` | The evidence ID failed its integrity check or the latest topic no longer has a unique matching passage | An operator corrected the source during generation |
| `current_passage` | The API confirmed the indexed passage and source fields after generating the answer | Swiggy revenue from operations |

**Citation checked** compares the stored summary with its content-derived ID and the current database record. It does not fetch or validate the PDF. Keep one concise passage per topic. A section long enough to produce multiple chunks under one topic triggers the ambiguity check. Use distinct, specific topics when reviewing such sections.

The metric check requires meaningful question words to occur in the topic or passage. It can reject synonyms, and token overlap cannot prove that two statements mean the same thing. Checks for numbers and periods are intentionally conservative. Use the listed topics when a supported question is declined.

### Test the safeguards

Run `python -m pytest tests/test_guardrails.py tests/test_notifications.py tests/test_reports.py -q` with the local database running. The tests include a changed figure, conflicting passages, a report correction during generation, unauthorized commitments, altered offers and an invented public draft. Test data stays in isolated database schemas.
