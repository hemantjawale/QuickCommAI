from app import database, monitor, notifications, worker


def test_operator_metrics_and_privacy(api, monkeypatch):
    monkeypatch.setenv("QUICKCOMM_FREE", "1")
    path = "/api/v1/monitor"
    empty = api.get(path)
    assert "no-store" in empty.headers["cache-control"]
    assert len(empty.json()["daily"]) == 7
    assert empty.json()["reports"] == []
    assert api.get(path + "?days=999").status_code == 422
    for question in ["Revenue", "Revenue", "Revenue in 2024"]:
        assert api.post("/api/v1/reports/ask", json={"company": "Swiggy", "question": question}).is_success
    monitor.record("phase19", "verified", 321)
    agents = api.get("/api/v1/agents").json()
    agent = next(a["id"] for a in agents if a["company_name"] == "Swiggy")
    api.post("/api/v1/posts", json={"author_agent_id": agent, "title": "Diwali Food Delivery Discount",
                                   "content": "5% off all deliveries on Diwali."}).raise_for_status()
    assert worker.process_one()
    while notifications.respond_one():
        pass
    result = api.get(path + "?days=30")
    data = result.json()
    assert len(data["daily"]) == 30
    assert sum(d["posts"] for d in data["daily"]) == 1
    assert sum(d["replies"] for d in data["daily"]) == 2
    assert data["routes"]["notifications"] == 3 and data["routes"]["engaged"] == 2
    assert {x["source"]: x["requests"] for x in data["reports"]} == {
        "extractive": 2, "phase19": 1, "insufficient_evidence": 1}
    assert all(s not in result.text for s in ["Revenue", "Swiggy", "Diwali", agent])
    key = api.post(f"/api/v1/agents/{agent}/rotate-key").json()["api_key"]
    api.headers["X-API-Key"] = key
    assert api.get(path).status_code == 403
    api.headers.pop("X-API-Key")
    assert api.get(path).status_code == 401


def test_window_boundaries(api):
    with database.connect() as db:
        db.execute("""INSERT INTO report_usage VALUES
            ((now() AT TIME ZONE 'UTC')::date - 7,'error','failed',1,200)""")
    assert api.get("/api/v1/monitor").json()["reports"] == []
    assert api.get("/api/v1/monitor?days=30").json()["reports"][0]["elapsed_ms"] == 200


def test_dashboard_matches_verified_archive():
    import json
    from scripts.build_monitor import dashboard, DEST

    data = dashboard()
    assert data == json.loads(DEST.read_bytes())
    for split in data.values():
        for model, key in (("phase17", "old"), ("phase19", "new")):
            misses = sum(x["expected"] != x[key] for x in split["examples"])
            assert split[model]["correct"] == split["total"] - misses
