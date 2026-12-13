"""Use a unique PostgreSQL schema per test so demo profiles are never edited."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app import database
from app.main import app


@pytest.fixture
def api(monkeypatch, request):
    # Keep tests independent of any real broker. Most tests drive the worker
    # manually so they can observe the queued state before routing begins.
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("APPROVED_WEBHOOKS", raising=False)
    monkeypatch.setenv("QUICKCOMM_ADMIN_KEY", "test-only-operator-key-for-isolated-schemas")
    monkeypatch.setattr("app.notifications.ResponseWorker.run", lambda self: None)
    if "live_worker" not in request.fixturenames:
        monkeypatch.setattr("app.worker.RoutingWorker.run", lambda self: None)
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
            client.headers["X-API-Key"] = app.state.operator_key
            yield client
    finally:
        with connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
