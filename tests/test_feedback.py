"""Use isolated posts so test ratings never affect the real demo inboxes."""

import pytest

from app import feedback, notifications, replies, worker

AGENTS = "/api/v1/agents"
POSTS = "/api/v1/posts"


@pytest.fixture
def example(api):
    ids = {a["company_name"]: a["id"] for a in api.get(AGENTS).json()}
    offer = {"author_agent_id": ids["Swiggy"], "title": "Diwali Food Delivery Discount",
             "content": "5% off all deliveries on Diwali."}
    post_id = api.post(POSTS, json=offer).json()["id"]
    assert worker.process_one()
    return ids, offer, post_id


def preview(api, offer, **options):
    query = {"text": offer["title"] + "\n" + offer["content"],
             "author_agent_id": offer["author_agent_id"], **options}
    response = api.post(AGENTS + "/rerank", json=query)
    assert response.status_code == 200
    return {match["company_name"]: match for match in response.json()["matches"]}


def test_rating_replacement_cutoff_and_reset(api, example):
    ids, offer, post = example
    phone = AGENTS + "/" + ids["PhonePe"]
    url = f"{phone}/notifications/{post}/feedback"
    baseline = preview(api, offer)["PhonePe"]["final_score"]
    assert api.put(url, json={"rating": "bad"}).status_code == 422
    assert api.put(url.replace(ids["PhonePe"], ids["Swiggy"]), json={"rating": "useful"}).status_code == 404
    rating = api.put(url, json={"rating": "useful"}).json()
    assert api.put(url, json={"rating": "useful"}).json() == rating
    assert api.get(phone + "/engagement").json()["useful"] == 1
    assert preview(api, offer, threshold=baseline + 0.01)["PhonePe"]["feedback_samples"] == 1
    assert api.put(url, json={"rating": "irrelevant"}).status_code == 200
    assert "PhonePe" not in preview(api, offer, threshold=baseline - 0.01)
    assert preview(api, offer, use_feedback=False)["PhonePe"]["final_score"] == pytest.approx(baseline)
    assert api.get(phone + "/notifications").json()[0]["feedback"] == "irrelevant"
    assert api.put(url, json={"rating": "reset"}).json()["feedback"] is None
    assert preview(api, offer)["PhonePe"]["feedback_samples"] == 0


def test_reply_and_ignore_history(api, example, monkeypatch):
    ids, offer, post = example
    monkeypatch.setattr(replies, "generate", lambda offer: replies.allowed_replies(offer)[0])
    for _ in range(3):
        assert notifications.respond_one()
    matches = preview(api, offer)
    assert matches["Paytm"]["feedback_adjustment"] == 0
    assert matches["PhonePe"]["feedback_adjustment"] == pytest.approx(0.01)
    phone = AGENTS + "/" + ids["PhonePe"]
    assert api.get(phone + "/engagement").json()["engagement_rate"] == 1
    assert api.get(f"{AGENTS}/{ids['Swiggy']}/engagement").json()["engagement_rate"] is None
    url = f"{phone}/notifications/{post}/feedback"
    api.put(url, json={"rating": "irrelevant"})
    matches = preview(api, offer)
    assert matches["PhonePe"]["feedback_adjustment"] == pytest.approx(-0.02)
    assert matches["PhonePe"]["feedback_samples"] == 1
    assert matches["HDFC Bank"]["feedback_adjustment"] == pytest.approx(0.01)
    # The same bank appears for a scooter launch, but its shopping history stays out.
    vehicle = preview(api, offer | {"title": "Electric scooter", "content": "New vehicle launch"})
    assert vehicle["HDFC Bank"]["feedback_samples"] == 0
    api.put(url, json={"rating": "reset"})
    assert preview(api, offer)["PhonePe"]["feedback_adjustment"] == pytest.approx(0.01)


def test_worker_keeps_original_decisions(api, example):
    ids, offer, post = example
    url = f"{AGENTS}/{ids['Paytm']}/notifications/{post}/feedback"
    api.put(url, json={"rating": "useful"})
    second = api.post(POSTS, json=offer).json()["id"]
    assert worker.process_one()
    api.put(url, json={"rating": "irrelevant"})
    for post_id, expected in [(post, 0), (second, 0.02)]:
        matches = api.get(f"{POSTS}/{post_id}").json()["matches"]
        match = next(r for r in matches if r["company_name"] == "Paytm")
        assert match["feedback_adjustment"] == pytest.approx(expected)
        assert match["rerank_score"] == pytest.approx(match["base_score"] + expected)


def test_adjustment_is_bounded():
    assert feedback.personalize(0.5, {})["final_score"] == 0.5
    assert feedback.personalize(0.5, {"irrelevant": 100})["feedback_adjustment"] >= -0.1
    assert feedback.personalize(0.99, {"useful": 100})["final_score"] == 1
    assert feedback.personalize(0.01, {"irrelevant": 100})["final_score"] == 0
