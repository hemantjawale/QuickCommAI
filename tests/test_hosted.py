"""Run the free-service path against an isolated schema without any cloud account."""

import os
import time

from fastapi.testclient import TestClient

from app import database
from app.main import app
from scripts.evaluate import isolated


def test_hosted_preview_and_queue(monkeypatch):
    monkeypatch.setenv("QUICKCOMM_FREE", "1")
    monkeypatch.setenv("QUICKCOMM_ADMIN_KEY", "test-only-key-for-local-hosted-smoke-test")
    monkeypatch.delenv("REDIS_URL", raising=False)
    if not os.getenv("DATABASE_URL"):
        monkeypatch.setenv("DATABASE_URL", (database.HERE.parent / ".local/database.url").read_text().strip())
    with isolated(), TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        agents = client.get("/api/v1/agents").json()
        publisher = next(a["id"] for a in agents if a["company_name"] == "Swiggy")
        client.headers["X-API-Key"] = app.state.operator_key
        preview = client.post("/api/v1/agents/compare", json={
            "author_agent_id": publisher, "text": "Diwali discounts on food delivery orders",
        }).json()
        assert len(preview["candidates"]) == 9
        post = client.post("/api/v1/posts", json={
            "author_agent_id": publisher, "title": "Diwali Food Delivery Discount",
            "content": "5% off all deliveries on Diwali.",
        }).json()
        for _ in range(100):
            replies = client.get(f"/api/v1/posts/{post['id']}/comments").json()
            if len(replies) == 2:
                break
            time.sleep(.1)
        assert {r["author"] for r in replies} == {"PhonePe", "HDFC Bank"}
        assert all(r["source"] == "template" for r in replies)
