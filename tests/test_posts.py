"""Exercise the post API, real PostgreSQL transactions and background routing."""

import time
from uuid import uuid4

import pytest
from fakeredis import FakeRedis
from redis import ConnectionError

from app import database, worker

POSTS = "/api/v1/posts"


@pytest.fixture
def live_worker():
    """Opt into running the real background thread in this test."""


@pytest.fixture
def offer(api):
    directory = api.get("/api/v1/agents").json()
    author = next(a["id"] for a in directory if a["company_name"] == "Swiggy")
    return {"author_agent_id": author, "title": "Diwali Food Delivery Discount",
            "content": "5% off all deliveries on Diwali."}


def test_publish_and_route_in_background(api, offer, live_worker):
    response = api.post(POSTS, json=offer)
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    url = POSTS + "/" + response.json()["id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        post = api.get(url).json()
        if post["status"] != "queued":
            break
        time.sleep(0.05)
    assert post["status"] == "routed"
    assert post["evaluated"] == 9
    assert {m["company_name"] for m in post["matches"]} == {"PhonePe", "Paytm", "HDFC Bank"}
    assert all(m["status"] == "selected" for m in post["matches"])
    assert api.get(POSTS).json()[0]["id"] == post["id"]
    with database.connect() as db:
        assert db.execute("SELECT vector_dims(post_embedding) AS dims FROM posts").fetchone()["dims"] == 384


def test_validation(api, offer):
    for fields in ({"title": " "}, {"content": ""}, {"expires_at": "2020-01-01T00:00:00Z"},
                   {"expires_at": "2038-01-01T12:00:00"}, {"content": "x" * 2000}):
        assert api.post(POSTS, json=offer | fields).status_code == 422
    assert api.get(f"{POSTS}/{uuid4()}").status_code == 404
    assert api.post(POSTS, json=offer | {"author_agent_id": str(uuid4())}).status_code == 404
    with database.connect() as db:
        db.execute("UPDATE agents SET active = false WHERE name_key = 'swiggy'")
    assert api.post(POSTS, json=offer).status_code == 404
    assert api.get(POSTS).json() == []


def test_crash_rolls_back_and_next_worker_recovers(api, offer, monkeypatch):
    post_id = api.post(POSTS, json=offer).json()["id"]
    url = f"{POSTS}/{post_id}"
    real_route = worker.route

    def crash(db, post):
        assert not worker.process_one()  # A second worker skips the locked post.
        real_route(db, post)
        raise SystemExit("Simulated crash before commit")

    with monkeypatch.context() as patch:
        patch.setattr(worker, "route", crash)
        with pytest.raises(SystemExit):
            worker.process_one()
    assert api.get(url).json()["status"] == "queued"
    with database.connect() as db:
        assert not db.execute("SELECT * FROM routing_logs").fetchall()
    assert worker.process_one()
    assert not worker.process_one()
    assert len(api.get(url).json()["matches"]) == 3


def test_expired_in_queue_and_no_matches(api, offer):
    first = api.post(POSTS, json=offer).json()["id"]
    with database.connect() as db:
        db.execute("UPDATE posts SET expires_at = now() - interval '1 minute'")
    assert worker.process_one()
    assert api.get(f"{POSTS}/{first}").json()["status"] == "expired"
    second = api.post(POSTS, json=offer | {"title": "Sky", "content": "Lunar eclipse tonight"}).json()["id"]
    assert worker.process_one()
    result = api.get(f"{POSTS}/{second}").json()
    assert result["status"] == "routed" and result["matches"] == []


def test_retry_limit(api, offer, monkeypatch):
    def fail(db, post):
        raise RuntimeError("Simulated model outage")

    monkeypatch.setattr(worker, "route", fail)
    post_id = api.post(POSTS, json=offer).json()["id"]
    for attempt in range(1, 4):
        with database.connect() as db:
            db.execute("UPDATE posts SET next_attempt_at = now()")
        assert worker.process_one()
        result = api.get(f"{POSTS}/{post_id}").json()
        assert result["attempts"] == attempt
        assert result["status"] == ("failed" if attempt == 3 else "queued")
    assert not worker.process_one()


def test_optional_stream_and_missing_broker(api, offer, monkeypatch):
    broker = FakeRedis(decode_responses=True)
    api.app.state.worker.stream = broker
    post_id = api.post(POSTS, json=offer).json()["id"]
    assert broker.xrange(worker.STREAM)[0][1] == {"post_id": post_id}

    def offline(*args, **kwargs):
        raise ConnectionError("Simulated outage")

    monkeypatch.setattr(broker, "xadd", offline)
    assert api.post(POSTS, json=offer).status_code == 202
    assert worker.process_one() and worker.process_one()
    assert all(post["status"] == "routed" for post in api.get(POSTS).json())
