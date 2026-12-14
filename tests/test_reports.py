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
