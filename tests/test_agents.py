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
