from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app import database, reports


def test_chunks_overlap_and_preserve_end():
    words = ["blue"] * 300 + ["final"]
    section = reports.Section(page=4, topic="Product sales", text=" ".join(words))
    parts = list(reports.chunks(section))
    assert [len(part.split()) for part in parts] == [144, 144, 61]
    assert parts[-1].endswith("final")


def test_reject_untrusted_reports():
    for change in [{"url": "https://www.swiggy.com.other.example/doc.pdf"},
                   {"period_end": date.today() + timedelta(days=1)},
                   {"sections": []}]:
        with pytest.raises(ValidationError):
            reports.Report.model_validate(reports.SEEDS[0] | change)


def test_reports_are_isolated_and_replaceable(api):
    with database.connect() as db:
        reports.seed_reports(db)
        assert db.execute("SELECT count(*) AS n FROM report_chunks").fetchone()["n"] == 23
        top = reports.retrieve(db, "Swiggy", "What was the latest revenue?")[0]
        assert top["page"] == 5 and "7,571" in top["passage"]
        for year in (2024, 2025):
            report = reports.Report.model_validate(reports.SEEDS[0] | {
                "company": "Swiggy", "period_end": f"{year}-03-31",
                "sections": [{"topic": "Revenue", "text": "Old operating revenue was lower.", "page": 1}],
            })
            assert reports.index(db, report) == 1
        assert reports.retrieve(db, "Swiggy", "Old operating revenue was lower.")[0]["period_end"] == top["period_end"]
        correction = reports.Report.model_validate(reports.SEEDS[0] | {
            "sections": [{"topic": "Correction", "text": "The earlier figure was withdrawn.", "page": 2}],
        })
        assert reports.index(db, correction) == 1
        reports.seed_reports(db)
        items = reports.retrieve(db, "Swiggy", "Revenue")
        assert len(items) == 1 and items[0]["topic"] == "Correction"
        assert not reports.retrieve(db, "Unknown", "Revenue")
        assert reports.retrieve(db, "Airtel", "Mobile ARPU")[0]["topic"] == "Mobile ARPU"


def test_report_access_and_grounding(api, monkeypatch):
    monkeypatch.setenv("QUICKCOMM_FREE", "1")
    url = "/api/v1/reports"
    catalog = api.get(url).json()
    assert len(catalog) == 6
    for record in catalog:
        for topic in record["topics"]:
            query = {"company": record["company"], "question": topic}
            answer = api.post(url + "/ask", json=query).json()
            assert answer["source"] == "extractive", query
            citation = answer["citations"][0]
            assert citation["topic"] == topic
            assert citation["url"] == record["url"] + "#page=" + str(citation["page"])
    for question in ("What was the latest UPI cashback discount?", "Revenue for 2024?",
                     "What was the Swiggy delivery profit?", "What was Paytm revenue?"):
        reply = api.post(url + "/ask", json={"company": "Swiggy", "question": question}).json()
        assert reply["source"] == "insufficient_evidence" and not reply["citations"]
    assert api.put(url, json=reports.SEEDS[0]).json()["chunks"] == 4
    agent = api.get("/api/v1/agents").json()[0]["id"]
    key = api.post(f"/api/v1/agents/{agent}/rotate-key").json()["api_key"]
    api.headers["X-API-Key"] = key
    assert api.put(url, json=reports.SEEDS[0]).status_code == 403
    assert api.post(url + "/ask", json=query).status_code == 403
    api.headers.pop("X-API-Key")
    assert api.get(url).status_code == 401


def test_unverified_llm_output_falls_back(api, monkeypatch, tmp_path):
    from app import replies

    monkeypatch.setenv("QUICKCOMM_PHASE19", "0")
    (tmp_path / "qwen.gguf").touch()
    monkeypatch.setattr(replies, "LLM", tmp_path)
    monkeypatch.delenv("QUICKCOMM_FREE", raising=False)
    monkeypatch.setattr(replies, "constrained", lambda *_: "Invented revenue")
    answer = api.post("/api/v1/reports/ask", json={
        "company": "Swiggy", "question": "What was the latest revenue?",
    }).json()
    assert answer["source"] == "extractive"
    assert "7,571" in answer["answer"] and "Invented" not in answer["answer"]
