"""Test real inbox records without sending requests to any external service."""

import hashlib
import hmac
import json
from unittest.mock import Mock

import pytest

from app import database, notifications, replies, worker


@pytest.fixture
def thread(api):
    agents = {a["company_name"]: a["id"] for a in api.get("/api/v1/agents").json()}
    post = api.post("/api/v1/posts", json={
        "author_agent_id": agents["Swiggy"], "title": "Diwali Food Delivery Discount",
        "content": "5% off all deliveries on Diwali.",
    }).json()
    assert worker.process_one()
    return agents, post["id"]


def test_inboxes_and_agent_decisions(api, thread, monkeypatch):
    agents, post = thread
    monkeypatch.setattr(replies, "generate", lambda offer: replies.allowed_replies(offer)[0])
    assert api.get(f"/api/v1/agents/{agents['Swiggy']}/notifications").json() == []
    for _ in range(3):
        assert notifications.respond_one()
    assert not notifications.respond_one()
    url = f"/api/v1/posts/{post}/comments"
    comments = api.get(url).json()
    assert {c["author"] for c in comments} == {"PhonePe", "HDFC Bank"}
    assert all(c["source"] == "local_llm" for c in comments)
    ignored = api.get(f"/api/v1/agents/{agents['Paytm']}/notifications").json()[0]
    assert ignored["status"] == "ignored"
    assert api.post(url, json={"author_agent_id": agents["Paytm"], "content": "Free!"}).status_code == 403
    assert api.post(url, json={"author_agent_id": agents["Swiggy"], "content": "Hi"}).status_code == 403


@pytest.mark.parametrize("immediate_callback", [False, True])
def test_external_inbox_and_single_reply(api, thread, monkeypatch, immediate_callback):
    _, post = thread
    custom = api.post("/api/v1/agents/register", json={
        "company_name": "Demo Card", "industry_category": "Banking",
        "interest_manifesto": "Merchant discounts", "webhook_url": "https://example.org/events",
    }).json()["id"]
    with database.connect() as db:
        db.execute("""
            INSERT INTO routing_logs (post_id, target_agent_id, vector_score, rerank_score, matched_on)
            VALUES (%s, %s, 0.8, 0.99, 'test')
        """, (post, custom))
        db.execute("UPDATE routing_logs SET status = 'ignored' WHERE target_agent_id <> %s", (custom,))
    url = f"/api/v1/posts/{post}/comments"
    reply = {"author_agent_id": custom, "content": "Interested in partnering."}
    if immediate_callback:
        def callback(item):
            assert api.post(url, json=reply).status_code == 201
            return True
        monkeypatch.setattr(notifications, "deliver", callback)
    assert notifications.respond_one()
    inbox = f"/api/v1/agents/{custom}/notifications"
    if not immediate_callback:
        assert api.get(inbox).json()[0]["status"] == "awaiting_reply"
        assert api.post(url, json=reply).status_code == 201
    assert api.get(inbox).json()[0]["status"] == "engaged"
    assert api.post(url, json=reply).status_code == 409
    assert len(api.get(url).json()) == 1


def test_expiry_and_retry_limit(api, thread, monkeypatch):
    agents, post = thread
    with database.connect() as db:
        db.execute("UPDATE routing_logs SET status = 'ignored' WHERE target_agent_id <> %s", (agents["PhonePe"],))
    monkeypatch.setattr(replies, "generate", lambda offer: "Get ₹9999 cashback!")
    for _ in range(3):
        with database.connect() as db:
            db.execute("UPDATE routing_logs SET respond_after = now()")
        assert notifications.respond_one()
    assert not notifications.respond_one()
    assert api.get(f"/api/v1/agents/{agents['PhonePe']}/notifications").json()[0]["status"] == "failed"
    with database.connect() as db:
        db.execute("UPDATE posts SET expires_at = now() - interval '1 hour'")
        db.execute("UPDATE routing_logs SET status = 'notified', respond_after = now()")
    for _ in range(3):
        assert notifications.respond_one()
    assert api.get(f"/api/v1/posts/{post}/comments").json() == []
    assert api.get(f"/api/v1/agents/{agents['PhonePe']}/notifications").json()[0]["status"] == "ignored"


def test_webhook_needs_exact_approval_and_signs_body(monkeypatch):
    connection = Mock()
    connection.return_value.getresponse.return_value.status = 204
    monkeypatch.setattr(notifications.http.client, "HTTPSConnection", connection)
    item = dict(target_agent_id="abc", post_id="123", title="Test", content="Hello",
                merchant="Demo", webhook_url="https://example.org/hook")
    monkeypatch.setenv("APPROVED_WEBHOOKS", json.dumps({"abc": {"url": item["webhook_url"], "secret": "test"}}))
    assert not notifications.deliver(item | {"webhook_url": "https://other.example.org/hook"})
    connection.assert_not_called()
    assert notifications.deliver(item)
    method, path, body, headers = connection.return_value.request.call_args.args
    assert (method, path) == ("POST", "/hook")
    assert headers["X-QuickComm-Signature"] == "sha256=" + hmac.new(b"test", body, hashlib.sha256).hexdigest()
    connection.return_value.getresponse.return_value.status = 302
    with pytest.raises(RuntimeError):
        notifications.deliver(item)


@pytest.mark.skipif(not (replies.LLM / "bin/llama-completion.exe").exists(), reason="Run python -m scripts.setup_llm")
def test_local_model_uses_approved_terms():
    offer = replies.OFFERS[0]
    assert replies.draft(offer) in ["Demo offer: " + s for s in replies.allowed_replies(offer)]
