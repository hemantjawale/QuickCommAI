"""Use a unique PostgreSQL schema per test so demo profiles are never edited."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app import database
from app.main import app


@pytest.fixture
def api(monkeypatch):
    schema = sql.Identifier("test_" + uuid4().hex)
    connect = database.connect
    with connect() as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))

    def isolated_connection():
        db = connect()
        db.execute(sql.SQL("SET search_path TO {}, public").format(schema))
        return db

    monkeypatch.setattr(database, "connect", isolated_connection)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        with connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def test_seed_preserves_edits(api):
    with database.connect() as db:
        db.execute("UPDATE agents SET description = 'Edited' WHERE name_key = 'phonepe'")
    database.initialize()
    profiles = api.get("/agents").json()
    assert len(profiles) == 10
    assert any(p["name"] == "PhonePe" and p["description"] == "Edited" for p in profiles)


def test_legacy_registration(api):
    profile = api.get("/agents").json()[0]
    profile["name"] = "Demo Shop"
    assert api.post("/agents", json=profile).status_code == 201
    assert profile in api.get("/agents").json()
    profile["name"] = "  DEMO SHOP  "
    assert api.post("/agents", json=profile).status_code == 409
    profile["interests"] = ["  "]
    assert api.post("/agents", json=profile).status_code == 422


SEARCH = "/api/v1/agents/search"


def test_new_agent_is_searchable(api):
    text = "Telescope rentals for amateur astronomy clubs"
    profile = dict(company_name="Night Sky", industry_category="Science",
                   webhook_url="https://example.org/events", interest_manifesto=text)
    saved = api.post("/api/v1/agents/register", json=profile)
    assert saved.status_code == 201
    matches = api.post(SEARCH, json={"text": text, "limit": 1}).json()
    assert len(matches) == 1
    assert matches[0]["id"] == saved.json()["id"]
    assert matches[0]["similarity"] > 0.99


def test_semantics_and_filters(api):
    agents = api.get("/api/v1/agents").json()
    author = next(a["id"] for a in agents if a["company_name"] == "Ather Energy")
    query = dict(text="Battery powered two wheelers", limit=10, author_agent_id=author,
                 excluded_industries=["BANKING"])
    with database.connect() as db:
        db.execute("UPDATE agents SET active = false WHERE name_key = 'airtel'")
    matches = api.post(SEARCH, json=query).json()
    assert matches[0]["company_name"] == "Bajaj Auto"
    assert len(matches) == 7
    assert all(m["company_name"] not in ("Airtel", "Ather Energy", "HDFC Bank") for m in matches)
    scores = [m["similarity"] for m in matches]
    assert scores == sorted(scores, reverse=True)


def test_search_validation(api):
    for query in [{"text": " "}, {"text": "test", "limit": 51}, {"text": "x", "limit": 0}]:
        assert api.post(SEARCH, json=query).status_code == 422


def test_delivery_offer_finds_payment_partners(api):
    agents = api.get("/api/v1/agents").json()
    swiggy = next(a["id"] for a in agents if a["company_name"] == "Swiggy")
    query = dict(text="Diwali discounts on food delivery orders", author_agent_id=swiggy, limit=2)
    matches = api.post(SEARCH, json=query).json()
    assert {m["company_name"] for m in matches} == {"PhonePe", "Paytm"}


HYBRID = "/api/v1/agents/hybrid-search"


def test_hybrid_explains_new_payment_partner(api):
    agents = api.get("/api/v1/agents").json()
    swiggy = next(a["id"] for a in agents if a["company_name"] == "Swiggy")
    query = dict(text="5% off all deliveries on Diwali.", author_agent_id=swiggy, limit=3)
    baseline = api.post(SEARCH, json=query).json()
    assert "HDFC Bank" not in {m["company_name"] for m in baseline}
    matches = api.post(HYBRID, json=query).json()
    assert [m["company_name"] for m in matches] == ["PhonePe", "Paytm", "HDFC Bank"]
    bank = matches[-1]
    assert not bank["shared_terms"]
    assert "cashback" in bank["business_reasons"][0]
    assert bank["candidate_score"] == pytest.approx(bank["similarity"] + 0.25)


def test_every_path_respects_filters(api):
    with database.connect() as db:
        db.execute("UPDATE agents SET active = false WHERE name_key = 'paytm'")
        author = db.execute("SELECT id FROM agents WHERE name_key = 'phonepe'").fetchone()["id"]
    query = dict(text="Food delivery discounts", author_agent_id=str(author),
                 excluded_industries=["Banking"], limit=50)
    results = api.post(HYBRID, json=query).json()
    assert len({m["id"] for m in results}) == len(results) == 7
    assert not {"Paytm", "PhonePe", "HDFC Bank"} & {m["company_name"] for m in results}


def test_business_rules_require_topic_action_and_capability(api):
    profile = dict(company_name="Savings Demo", industry_category="Banking",
                   webhook_url="https://example.org/events", interest_manifesto="Savings deposits")
    assert api.post("/api/v1/agents/register", json=profile).status_code == 201

    def partners(text):
        rows = api.post(HYBRID, json={"text": text, "limit": 50}).json()
        return {r["company_name"] for r in rows if r["business_reasons"]}

    assert partners("Delivery delays due to rain") == set()
    assert partners("A new sale") == set()
    assert partners("Hotel discounts") == {"HDFC Bank", "PhonePe", "Paytm"}
    assert partners("Electric scooter launch") == {"HDFC Bank"}
    assert partners("Car financing") == {"Ather Energy", "Bajaj Auto"}


def test_keyword_bonus_counts_distinct_stems(api):
    query = {"text": "Hotels hotel hotels flights travel airline", "limit": 1}
    match = api.post(HYBRID, json=query).json()[0]
    assert match["company_name"] == "MakeMyTrip"
    assert match["shared_terms"].count("hotel") == 1
    assert match["keyword_bonus"] == pytest.approx(0.15)
    assert match["business_bonus"] == 0


def test_other_paths_can_recover_agents_outside_vector_top_50(api, monkeypatch):
    # Control only the vector distances. PostgreSQL still runs the real three searches.
    import json

    near = [1.0, 0.0] + [0.0] * 382
    farther = [0.99, 0.1] + [0.0] * 382
    monkeypatch.setattr(database, "embed", lambda text: near)
    with database.connect() as db:
        db.execute("UPDATE agents SET active = false")
        db.execute("""
            INSERT INTO agents (company_name, name_key, industry_category, description,
                                interests, looking_for, interest_manifesto, interest_embedding)
            SELECT 'Demo ' || n, 'demo' || n, 'Retail', 'Clothes',
                   '{Fashion}', '{Fashion}', 'Fashion', %s::vector
            FROM generate_series(1, 55) n
        """, (json.dumps(near),))
        db.execute("""
            UPDATE agents SET active = true, interest_embedding = %s::vector
            WHERE name_key IN ('hdfc bank', 'zomato')
        """, (json.dumps(farther),))

    query = {"text": "5% off all deliveries", "limit": 2}
    results = api.post(HYBRID, json=query).json()
    assert [r["company_name"] for r in results] == ["HDFC Bank", "Zomato"]
    assert results[0]["business_reasons"] and not results[0]["shared_terms"]
    assert results[1]["shared_terms"] and not results[1]["business_reasons"]


RERANK = "/api/v1/agents/rerank"


def test_rerank_payment_partners_and_exclusions(api):
    agents = api.get("/api/v1/agents").json()
    swiggy = next(a["id"] for a in agents if a["company_name"] == "Swiggy")
    query = {"text": "Diwali discounts on food delivery orders", "author_agent_id": swiggy}
    preview = api.post(RERANK, json=query).json()
    assert preview["evaluated"] == 9
    assert preview["threshold"] == 0.75
    assert {m["company_name"] for m in preview["matches"]} == {"PhonePe", "Paytm", "HDFC Bank"}
    scores = [m["final_score"] for m in preview["matches"]]
    assert scores == sorted(scores, reverse=True)
    assert all(0.75 <= score <= 1 for score in scores)
    for match in preview["matches"]:
        assert match["matched_on"] in match["checks"]
        assert "interest_manifesto" not in match
    query["excluded_industries"] = ["fintech"]
    assert [m["company_name"] for m in api.post(RERANK, json=query).json()["matches"]] == ["HDFC Bank"]


def test_rerank_can_return_nobody(api):
    for text in ("Lunar eclipse will occur tonight", "Delivery delays", "!!!"):
        assert api.post(RERANK, json={"text": text}).json()["matches"] == []
    for word in ("cancelled", "expired", "withdrawn"):
        result = api.post(RERANK, json={"text": "Food delivery discounts " + word}).json()
        assert result["matches"] == [] and result["skipped"]


def test_rerank_direct_match_and_controls(api):
    text = "Telescope rentals for amateur astronomy clubs"
    profile = dict(company_name="Night Sky", industry_category="Science",
                   webhook_url="https://example.org/events", interest_manifesto=text)
    assert api.post("/api/v1/agents/register", json=profile).status_code == 201
    result = api.post(RERANK, json={"text": text, "limit": 1}).json()
    assert result["evaluated"] == 11
    assert len(result["matches"]) == 1
    assert result["matches"][0]["company_name"] == "Night Sky"
    assert result["matches"][0]["matched_on"] == "original post"
    for overrides in [{"threshold": -0.1}, {"threshold": 1.1}, {"limit": 6}]:
        assert api.post(RERANK, json={"text": text, **overrides}).status_code == 422


def test_threshold_is_inclusive_and_limit_applies_last(api, monkeypatch):
    # Give the last candidate the highest AI score, regardless of hybrid order.
    from app import reranker

    monkeypatch.setattr(reranker, "score_pairs", lambda pairs: [0.1] * 8 + [0.75, 0.9])
    query = {"text": "Cloud storage services", "limit": 1}
    result = api.post(RERANK, json=query).json()
    assert result["passed"] == 2
    assert [m["final_score"] for m in result["matches"]] == [0.9]
