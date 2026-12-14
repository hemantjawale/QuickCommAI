"""Operator-only report refresh and retrieval-augmented answers."""
import json
import os
import re
import subprocess
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import database, monitor, replies, report_llm, reports, security

router = APIRouter(prefix="/api/v1/reports", tags=["Business reports"],
                   dependencies=[Depends(security.require_operator), Depends(security.preview_slot)])


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    company: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=3, max_length=300)


@router.get("")
def catalog():
    with database.connect() as db:
        return db.execute("""
            SELECT DISTINCT ON (company) company, period_end, title, url,
                ARRAY(SELECT DISTINCT topic FROM report_chunks WHERE report_id=r.id ORDER BY topic) AS topics
            FROM business_reports r WHERE period_end <= CURRENT_DATE
            ORDER BY company, period_end DESC
        """).fetchall()


@router.put("")
def publish(report: reports.Report):
    """Replace a reviewed company snapshot for this period. No remote URL is fetched."""
    with database.connect() as db:
        count = reports.index(db, report)
        if not count:
            raise HTTPException(422, "No usable text in the report.")
        return {"company": report.company, "period_end": report.period_end, "chunks": count}


# Keep the words that distinguish a metric from its neighbours. In particular,
# "delivery revenue" must not match consolidated revenue or delivery expenses.
FILLER = set("what was is are were how has did the a an in i do they it their for of from and "
             "to latest recent report reported last quarter results tell me about please show "
             "much many give its s company figure value number can you share most".split())


def refusal(query, row):
    question = query.question.casefold()
    if row["company"] != query.company or any(
        name.casefold() in question for name in reports.HOSTS if name != query.company
    ):
        return "company"
    if re.search(r"\b(20\d\d|fy\s*\d+|q[1-4]|forecast\w*|predict\w*|next|future|previous|"
                 r"yesterday|annual|historical|last year)\b", question):
        return "period"
    # This is a lookup tool. It cannot validate a supplied figure or calculate a new one.
    if re.search(r"\d|[%₹$€£]|<\|", question):
        return "claim"
    if row["evidence_id"] != reports.evidence_id(
        row["company"], row["period_end"], row["url"], row["page"], row["topic"], row["passage"]
    ):
        return "citation"
    question = question.replace(query.company.casefold(), "")
    terms = set(re.findall(r"[^\W\d_]+", question)) - FILLER
    topic = set(re.findall(r"[^\W\d_]+", row["topic"].casefold()))
    passage = set(re.findall(r"[^\W\d_]+", row["passage"].casefold()))
    if not 0.35 <= row["similarity"] <= 1.00001 or not terms or not terms <= topic | passage:
        return "metric"
    if re.search(r"\bhow (?:much|many)\b", question) and not re.search(r"\d", row["passage"]):
        return "metric"
    # A value mentioned in a comparison is not necessarily the requested total.
    if "revenue" in terms and "revenue" not in topic and not terms.intersection(topic):
        return "metric"
    return None


def abstain(reason):
    messages = {
        "company": "Ask about one company and select its report.",
        "period": "Only the latest indexed period is available. Choose a listed topic.",
        "claim": "Ask for a reported metric without supplying a figure or calculation.",
        "metric": "I couldn't verify that metric in the latest indexed report. Try a listed topic.",
        "citation": "The passage could not be verified against a unique current source. Check the report.",
    }
    return {"answer": messages[reason], "source": "insufficient_evidence",
            "verification": reason, "citations": []}


def generate_answer(question, row):
    # Only approved passages can appear in an answer. The question and the
    # report are untrusted data, neither can change the grammar or the source.
    fact = row["passage"]
    period = row["period_end"].isoformat()
    choices = [f"{row['company']} · Period ended {period}. {fact}",
               f"For the period ending {period}, {row['company']} reported the following. {fact}"]
    if (os.getenv("QUICKCOMM_FREE") != "1" and (replies.LLM / "qwen.gguf").is_file()
            and len(fact) <= 220 and len(question) <= 160):
        prompt = ("<|im_start|>user\nAnswer the question using only the evidence below.\n"
                  + json.dumps({"question": question, "evidence": fact, "period_end": period},
                               ensure_ascii=False) + "<|im_end|>\n<|im_start|>assistant\n")
        try:
            answer = replies.constrained(prompt, choices)
            if answer in choices:
                return answer, "local_llm"
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    return choices[0], "extractive"


@router.post("/ask")
def ask(query: Question):
    started = perf_counter()
    try:
        result = answer_report(query)
    except Exception:
        monitor.record("error", "failed", round((perf_counter() - started) * 1000))
        raise
    outcome = result.get("model_review", result["verification"])
    monitor.record(result["source"], outcome, round((perf_counter() - started) * 1000))
    return result


def answer_report(query: Question):
    with database.connect() as db:
        candidates = reports.retrieve(db, query.company, query.question)
    reason = refusal(query, candidates[0]) if candidates else "metric"
    if reason:
        return abstain(reason)
    row = candidates[0]
    # Close the database connection before CPU inference. Only the selected
    # company and its latest supported passage reach the adapter.
    review = report_llm.review(query.question, row)
    if review == "verified":
        answer, source = row["passage"], "phase19"
    elif review == "disabled":
        answer, source = generate_answer(query.question, row)
    else:
        # Keep the reviewed passage available even if the adapter abstains.
        # Do not retry with another LLM or present this as a generated answer.
        answer, source = row["passage"], "extractive"
    with database.connect() as db:
        if not reports.still_current(db, row):
            return abstain("citation")
    citation = {key: row[key] for key in ("evidence_id", "title", "company", "period_end", "page", "topic")}
    citation["url"] = f"{row['url']}#page={row['page']}"
    return {"answer": answer, "source": source, "citations": [citation], "model_review": review,
            "verification": "current_passage"}
