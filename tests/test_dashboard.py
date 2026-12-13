"""Ensure the public feed does not expose private routing or account data."""

from app import notifications, replies, worker


def test_dashboard_session_and_public_thread(api, monkeypatch):
    agents = {a["company_name"]: a["id"] for a in api.get("/api/v1/agents").json()}
    assert api.get("/api/v1/session").json() == {"role": "operator", "agent_id": None}
    author = agents["Swiggy"]
    key = api.post(f"/api/v1/agents/{author}/rotate-key").json()["api_key"]
    api.headers["X-API-Key"] = key
    assert api.get("/api/v1/session").json() == {"role": "agent", "agent_id": author}
    saved = api.post("/api/v1/posts", json={
        "title": "Diwali Food Delivery Discount", "content": "5% off all deliveries on Diwali.",
        "author_agent_id": author,
    }).json()["id"]
    api.headers.pop("X-API-Key")
    assert api.get("/api/v1/session").status_code == 401
    feed = "/api/v1/network"
    assert api.get(feed + "?discussions=true").json()["posts"] == []
    assert worker.process_one()
    monkeypatch.setattr(replies, "generate", lambda offer: replies.allowed_replies(offer)[0])
    while notifications.respond_one():
        pass
    view = api.get(feed + "?discussions=true&search=swiggy&ids=" + saved).json()
    assert view["totals"] == {"agents": 10, "posts": 1, "replies": 2}
    post = view["posts"][0]
    assert post["id"] == saved and len(post["replies"]) == 2
    assert "matches" not in post and "rerank_score" not in str(view)
    assert key not in str(view)
    assert api.get(feed + "?search=absent").json()["posts"] == []
    assert api.get(feed + "?ids=invalid").status_code == 422
    assert api.get("/api/v1/agents?search=Banking").json()[0]["company_name"] == "HDFC Bank"
