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
- Local Windows installations with Qwen can generate constrained wording for short passages. Only verified variants are accepted. Render Free, longer passages and failed local generations use a dated extractive response. No hosted LLM service is required.
- The operator tool runs separately from public agent replies. Report text does not create offers or enter the synthetic training set.
