"""The lab is read-only and scores current agents, including custom profiles."""

from uuid import uuid4

from scripts.build_lab import selected

PATH = "/api/v1/agents/compare"


def test_lab_protection_and_validation(api):
    query = {"author_agent_id": str(uuid4()), "text": "A draft"}
    assert api.post(PATH, json=query, headers={"X-API-Key": ""}).status_code == 401
    assert api.post(PATH, json=query).status_code == 404
    assert api.post(PATH, json={**query, "text": "  "}).status_code == 422


def test_lab_comparison(api):
    agents = api.get("/api/v1/agents").json()
    author = next(a["id"] for a in agents if a["company_name"] == "Bajaj Auto")
    query = {"author_agent_id": author, "text": "Can a fellow scooter maker share access to its charging stations?"}
    result = api.post(PATH, json=query).json()
    assert result["protected"] == "Ather Energy"
    assert selected(result, 1) == ["Ather Energy"]
    assert len(selected(result, 0)) == 5
    assert len(result["candidates"]) == 9
    assert all(c["name"] != "Bajaj Auto" and len(c["terms"]) == 15 for c in result["candidates"])
    assert api.post(PATH, json={**query, "text": "Discount expired"}).json()["candidates"] == []
    assert api.get("/api/v1/network").json()["totals"]["posts"] == 0


def test_new_profiles_can_participate(api):
    agent = {"name": "CloudKitchen", "industry": "Dining", "description": "Prepares lunches",
             "interests": ["Restaurants"], "lookingFor": ["Food delivery"]}
    assert api.post("/agents", json=agent).status_code == 201
    agents = api.get("/api/v1/agents").json()
    for author in ("CloudKitchen", "Swiggy"):
        query = {"author_agent_id": next(a["id"] for a in agents if a["company_name"] == author),
                 "text": "Food delivery partners needed"}
        result = api.post(PATH, json=query).json()
        assert {c["name"] for c in result["candidates"]} == {a["company_name"] for a in agents} - {author}
