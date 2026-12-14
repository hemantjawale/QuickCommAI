"""Turn reviewed business report sections into page-linked vector search results."""

from datetime import date
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tokenizers import Tokenizer

from app.embeddings import embed, load_model

SEEDS = json.loads(Path(__file__).with_name("reports.json").read_bytes())
HOSTS = {r["company"]: urlsplit(r["url"]).hostname for r in SEEDS}


class Section(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    page: int = Field(ge=1, le=10000)
    topic: str = Field(min_length=2, max_length=90)
    text: str = Field(min_length=12, max_length=3000)


class Report(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    company: str
    title: str = Field(min_length=3, max_length=140)
    period_end: date
    url: str = Field(max_length=600)
    sections: list[Section] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def validate_source(self):
        link = urlsplit(self.url)
        if (link.scheme != "https" or link.netloc != HOSTS.get(self.company)
                or link.fragment or not link.path.lower().endswith(".pdf")):
            raise ValueError("Use the company's approved HTTPS PDF host without a fragment.")
        if self.period_end > date.today():
            raise ValueError("The reporting period must have ended.")
        if sum(len(s.text) for s in self.sections) > 12000:
            raise ValueError("Submit a shorter selection of reviewed pages.")
        return self


@lru_cache(maxsize=1)
def chunk_tokenizer():
    # Clone the tokenizer so indexing long pages cannot change live inference.
    tokenizer = Tokenizer.from_str(load_model()[0].to_str())
    tokenizer.no_truncation()
    return tokenizer


def chunks(section):
    # Work within one page, preserving the page number for every citation.
    # Bound by actual MiniLM tokens so the embedding never silently drops the end.
    tokenizer = chunk_tokenizer()
    text = " ".join(section.text.split())
    offsets = tokenizer.encode(text, add_special_tokens=False).offsets
    for start in range(0, len(offsets), 120):
        end = min(start + 144, len(offsets))
        yield text[offsets[start][0]:offsets[end - 1][1]]
        if end == len(offsets):
            break


@lru_cache(maxsize=128)
def section_vector(text):
    # Cache only approved evidence. Operator questions are never cached.
    return json.dumps(embed(text))


def evidence_id(company, period_end, url, page, topic, passage):
    # An edit to the page, figure or topic must also change the citation ID.
    key = f"{company}|{period_end}|{url}|{page}|{topic}. {passage}"
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def still_current(db, row):
    # A correction or a new report can arrive while CPU inference is running.
    # Re-read the source and reject ambiguous passages sharing a topic.
    current = db.execute("""
        SELECT c.evidence_id, c.page, c.passage, r.title, r.url, r.period_end
        FROM business_reports r JOIN report_chunks c ON c.report_id = r.id
        WHERE r.company = %s AND lower(c.topic) = lower(%s)
          AND r.period_end = (SELECT max(period_end) FROM business_reports
                              WHERE company = r.company AND period_end <= CURRENT_DATE)
        LIMIT 2
    """, (row["company"], row["topic"])).fetchall()
    return len(current) == 1 and all(row[k] == v for k, v in current[0].items())


def index(db, report, *, seed=False):
    # One snapshot per company and period. A correction replaces all old chunks
    # in the same transaction. A restart never overwrites an operator correction.
    result = db.execute("""
        INSERT INTO business_reports (company, period_end, title, url)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (company, period_end) DO UPDATE
        SET title = excluded.title, url = excluded.url WHERE NOT %s
        RETURNING id
    """, (report.company, report.period_end, report.title, report.url, seed)).fetchone()
    if not result:
        return 0
    report_id = result["id"]
    db.execute("DELETE FROM report_chunks WHERE report_id=%s", (report_id,))
    rows = []
    for section in report.sections:
        for passage in chunks(section):
            content = section.topic + ". " + passage
            digest = evidence_id(report.company, report.period_end, report.url,
                                 section.page, section.topic, passage)
            rows.append((report_id, digest, section.page, section.topic, passage, section_vector(content)))
    with db.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO report_chunks (report_id, evidence_id, page, topic, passage, embedding)
            VALUES (%s, %s, %s, %s, %s, %s::vector) ON CONFLICT DO NOTHING
        """, rows)
        return cursor.rowcount


def seed_reports(db):
    for record in SEEDS:
        index(db, Report.model_validate(record), seed=True)


def retrieve(db, company, question):
    # First restrict to the latest period, then compare meaning within it.
    return db.execute("""
        WITH latest AS (
            SELECT * FROM business_reports WHERE company=%s AND period_end <= CURRENT_DATE
            ORDER BY period_end DESC LIMIT 1
        )
        SELECT c.evidence_id, c.topic, c.passage, c.page, r.company, r.period_end, r.title,
               r.url, 1 - (c.embedding <=> %s::vector) AS similarity
        FROM latest r JOIN report_chunks c ON c.report_id=r.id
        ORDER BY similarity DESC, evidence_id LIMIT 5
    """, (company, json.dumps(embed(question)))).fetchall()
