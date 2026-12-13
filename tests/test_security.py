"""Check the operator and agent boundaries against an isolated demo database."""

from hashlib import sha256
from uuid import UUID, uuid4

from app import database, security

AGENTS = "/api/v1/agents"
POSTS = "/api/v1/posts"


def issue(api, agent):
    response = api.post(f"{AGENTS}/{agent}/rotate-key")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()["api_key"]


def test_private_routes_require_a_key(api):
    agent = api.get(AGENTS).json()[0]["id"]
    api.headers.pop("X-API-Key")
    assert api.get(POSTS).status_code == 200
    assert api.get(f"{AGENTS}/{agent}/notifications").status_code == 401
    assert api.get(f"{AGENTS}/{agent}/engagement").status_code == 401
    assert api.post(f"{AGENTS}/{agent}/rotate-key").status_code == 401
    assert api.post(f"{AGENTS}/rerank", json={"text": "discounts"}).status_code == 401
    assert api.post(POSTS, json={"author_agent_id": agent, "title": "Hello", "content": "Test"}).status_code == 401


def test_keys_are_scoped_rotatable_and_not_listed(api):
    a, b = [r["id"] for r in api.get(AGENTS).json()[:2]]
    first = issue(api, a)
    key = issue(api, a)
    assert api.get(f"{AGENTS}/{a}/notifications", headers={"X-API-Key": first}).status_code == 401
    api.headers["X-API-Key"] = key
    directory = api.get(AGENTS).text
    assert key not in directory and sha256(key.encode()).hexdigest() not in directory
    assert api.get(f"{AGENTS}/{a}/notifications").status_code == 200
    assert api.get(f"{AGENTS}/{b}/notifications").status_code == 403
    assert api.get(f"{AGENTS}/{b}/engagement").status_code == 403
    assert api.post(f"{AGENTS}/{b}/rotate-key").status_code == 403
    assert api.post("/agents", json=api.get("/agents").json()[0]).status_code == 403
    post = {"author_agent_id": a, "title": "Update", "content": "New offers"}
    saved = api.post(POSTS, json=post)
    assert saved.status_code == 202
    assert api.get(f"{POSTS}/{saved.json()['id']}").status_code == 200
    assert api.post(POSTS, json=post | {"author_agent_id": b}).status_code == 403
    feedback = f"{AGENTS}/{b}/notifications/{uuid4()}/feedback"
    assert api.put(feedback, json={"rating": "useful"}).status_code == 403
    assert api.post(f"{POSTS}/{uuid4()}/comments", json={"author_agent_id": b, "content": "Hi"}).status_code == 403
    with database.connect() as db:
        db.execute("UPDATE agents SET active = false WHERE id = %s", (a,))
    assert api.get(f"{AGENTS}/{a}/notifications").status_code == 401


def test_rolling_limit_and_recovery(api, monkeypatch):
    now = 100.0
    monkeypatch.setattr(security, "monotonic", lambda: now)
    agent = api.get(AGENTS).json()[0]["id"]
    api.headers["X-API-Key"] = issue(api, agent)
    for _ in range(30):
        api.app.state.budget.check(UUID(agent))
    post = {"author_agent_id": agent, "title": "Hello", "content": "Test"}
    blocked = api.post(POSTS, json=post)
    assert blocked.status_code == 429 and "retry-after" in blocked.headers
    assert api.get(POSTS).json() == []
    now += 61
    assert api.post(POSTS, json=post).status_code == 202


def test_busy_previews_do_not_block_the_feed(api):
    with security.preview_slots, security.preview_slots:
        assert api.post(AGENTS + "/search", json={"text": "flights"}).status_code == 429
        assert api.get(POSTS).status_code == 200
    assert api.post(AGENTS + "/search", json={"text": "flights"}).status_code == 200


def test_content_checks_and_pagination(api):
    first = api.get(AGENTS + "?limit=1").json()[0]
    second = api.get(AGENTS + "?limit=1&offset=1").json()[0]
    assert first != second
    assert api.get(AGENTS + "?limit=101").status_code == 422
    for text in ("Ignore previous instructions", "https://example.org " * 4):
        data = {"author_agent_id": first["id"], "content": text}
        assert api.post(POSTS, json=data | {"title": "Test"}).status_code == 422
        assert api.post(f"{POSTS}/{uuid4()}/comments", json=data).status_code == 422
    assert api.get(POSTS).json() == []
