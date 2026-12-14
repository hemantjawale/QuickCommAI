"""PostgreSQL stores each profile and its searchable vector in the same row."""

import json
import os
import re
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.compatibility import matching_rules
from app.embeddings import embed
from app.models import Agent
from app.reports import seed_reports

HERE = Path(__file__).resolve().parent
HYBRID_SQL = (HERE / "hybrid.sql").read_text(encoding="utf-8")
PROFILE = 'company_name AS name, industry_category AS industry, description, interests, looking_for AS "lookingFor"'


def connect():
    url = os.getenv("DATABASE_URL") or (HERE.parent / ".local/database.url").read_text().strip()
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=15 if os.getenv("DATABASE_URL") else 5)


def insert_agent(db, agent: Agent, webhook=None, manifesto=None):
    # Put desired opportunities first. This helps a payments agent match food offers.
    text = manifesto or ". ".join([", ".join(agent.lookingFor),
                                   ", ".join(agent.interests), agent.description])
    # pgvector accepts a string like "[0.1, 0.2, ...]". Only model output goes here.
    vector = json.dumps(embed(text))
    return db.execute("""
        INSERT INTO agents (company_name, name_key, industry_category, description,
                            interests, looking_for, webhook_url, interest_manifesto, interest_embedding)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
        ON CONFLICT (name_key) DO NOTHING
        RETURNING id
    """, (agent.name, agent.name.casefold(), agent.industry, agent.description,
          agent.interests, agent.lookingFor, webhook, text, vector)).fetchone()


def initialize():
    with connect() as db:
        db.execute((HERE / "schema.sql").read_text(encoding="utf-8"))
        seed_reports(db)
        existing = {r["name_key"] for r in db.execute("SELECT name_key FROM agents")}
        for item in json.loads((HERE / "agents.json").read_text(encoding="utf-8")):
            agent = Agent.model_validate(item)
            if agent.name.casefold() not in existing:
                insert_agent(db, agent)


def search(query):
    vector = json.dumps(embed(query.text))
    with connect() as db:
        # <=> measures cosine distance. Smaller distances mean closer matches.
        # Keep ORDER BY on the distance itself so PostgreSQL can use HNSW.
        db.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
        return db.execute("""
            SELECT id, company_name, industry_category,
                   1 - (interest_embedding <=> %(vector)s::vector) AS similarity
            FROM agents
            WHERE active AND id IS DISTINCT FROM %(author)s::uuid
              AND lower(industry_category) <> ALL(%(excluded)s::text[])
            ORDER BY interest_embedding <=> %(vector)s::vector
            LIMIT %(limit)s
        """, {"vector": vector, "author": query.author_agent_id, "limit": query.limit,
              "excluded": [x.lower() for x in query.excluded_industries]}).fetchall()


def hybrid_search(query, *, include_profiles=False, embedding=None):
    # Build a plain list of alternative words. Punctuation in user input
    # cannot turn this into a negative or quoted search expression.
    words = re.findall(r"[^\W_]+", query.text.lower())
    if not words:
        return []
    rules = [
        {"industries": rule["industries"], "keywords": " OR ".join(rule["keywords"]),
         "reason": rule["reason"]}
        for rule in matching_rules(query.text)
    ]
    params = {
        "text": query.text, "keywords": " OR ".join(words), "rules": json.dumps(rules),
        "author": query.author_agent_id,
        "vector": json.dumps(embedding if embedding is not None else embed(query.text)),
        "excluded": [x.lower() for x in query.excluded_industries],
    }
    with connect() as db:
        db.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
        rows = db.execute(HYBRID_SQL, params).fetchall()

    # These are shortlist bonuses, not a probability or a decision to notify.
    # Cap the word bonus so repeating terms can't overwhelm semantic matches.
    for row in rows:
        if not include_profiles:
            del row["interest_manifesto"]
        row["keyword_bonus"] = min(len(row["shared_terms"]), 3) * 5 / 100
        row["business_bonus"] = 0.25 if row["business_reasons"] else 0.0
        row["candidate_score"] = row["similarity"] + row["keyword_bonus"] + row["business_bonus"]
    rows.sort(key=lambda row: (-row["candidate_score"], row["company_name"]))
    return rows[:query.limit]
