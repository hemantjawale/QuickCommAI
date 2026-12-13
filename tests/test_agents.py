"""Exercise the API against real MongoDB without touching the demo database."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.database import connect, seed_agents
from app.main import app


@pytest.fixture
def api(monkeypatch):
    # Each test gets an empty database. Delete only that database afterwards.
    name = "agentsphere_test_" + uuid4().hex
    monkeypatch.setenv("MONGO_DATABASE", name)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        with connect() as mongo:
            mongo.drop_database(name)


def test_seeding_preserves_changes(api):
    agents = app.state.agents
    agents.update_one({"_id": "phonepe"}, {"$set": {"description": "Edited"}})
    seed_agents(agents)
    profiles = api.get("/agents").json()
    assert len(profiles) == 10
    assert any(p["name"] == "PhonePe" and p["description"] == "Edited" for p in profiles)


def test_registration_and_duplicate(api):
    profile = api.get("/agents").json()[0]
    profile["name"] = "Demo Shop"
    assert api.post("/agents", json=profile).status_code == 201
    assert profile in api.get("/agents").json()
    profile["name"] = "  DEMO SHOP  "
    assert api.post("/agents", json=profile).status_code == 409


def test_blank_interest(api):
    profile = api.get("/agents").json()[0]
    profile.update(name="New Shop", interests=["   "])
    assert api.post("/agents", json=profile).status_code == 422
    assert len(api.get("/agents").json()) == 10
