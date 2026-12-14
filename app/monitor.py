"""Operator-only aggregates. Count each post once, even with several recipients."""
from datetime import timedelta
import logging
from typing import Literal

from fastapi import APIRouter, Depends, Response

from app import database, security

router = APIRouter(prefix="/api/v1", tags=["Dashboard"])
log = logging.getLogger(__name__)


def record(source, outcome, elapsed_ms):
    # Telemetry failures must never change a report answer or expose the prompt.
    try:
        with database.connect() as db:
            db.execute("""
                INSERT INTO report_usage (day, source, outcome, requests, elapsed_ms)
                VALUES ((now() AT TIME ZONE 'UTC')::date, %s, %s, 1, %s)
                ON CONFLICT (day, source, outcome) DO UPDATE SET
                    requests = report_usage.requests + 1,
                    elapsed_ms = report_usage.elapsed_ms + excluded.elapsed_ms
            """, (source, outcome, elapsed_ms))
    except Exception:
        log.warning("Report usage counter unavailable")


@router.get("/monitor", dependencies=[Depends(security.require_operator), Depends(security.preview_slot)])
def monitor(response: Response, days: Literal["7", "30"] = "7"):
    response.headers["Cache-Control"] = "private, no-store"
    with database.connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        now = db.execute("SELECT now() AS checked, (now() AT TIME ZONE 'UTC')::date AS today").fetchone()
        start = now["today"] - timedelta(days=int(days) - 1)
        # Aggregate the two event streams before joining to avoid multiplying counts.
        daily = db.execute("""
            WITH days AS (
                SELECT %s::date + i AS day FROM generate_series(0, %s::int - 1) AS i
            ), volume AS (
                SELECT (created_at AT TIME ZONE 'UTC')::date AS day, count(*) AS posts,
                       count(*) FILTER (WHERE status='routed') AS routed,
                       count(*) FILTER (WHERE status='failed') AS failed,
                       count(*) FILTER (WHERE status='queued') AS queued
                FROM posts WHERE created_at >= (%s::date::timestamp AT TIME ZONE 'UTC')
                GROUP BY 1
            ), activity AS (
                SELECT (created_at AT TIME ZONE 'UTC')::date AS day, count(*) AS replies
                FROM comments WHERE created_at >= (%s::date::timestamp AT TIME ZONE 'UTC')
                GROUP BY 1
            )
            SELECT day, coalesce(posts,0) AS posts, coalesce(routed,0) AS routed,
                   coalesce(queued,0) AS queued, coalesce(failed,0) AS failed,
                   coalesce(replies,0) AS replies
            FROM days LEFT JOIN volume USING(day) LEFT JOIN activity USING(day) ORDER BY day
        """, (start, int(days), start, start)).fetchall()
        routes = db.execute("""
            SELECT count(*) AS notifications, count(*) FILTER (WHERE status='engaged') AS engaged,
                   count(*) FILTER (WHERE status='ignored') AS ignored,
                   count(*) FILTER (WHERE status='failed') AS failed,
                   count(*) FILTER (WHERE feedback='useful') AS useful,
                   count(*) FILTER (WHERE feedback='irrelevant') AS irrelevant
            FROM routing_logs WHERE notified_at >= (%s::date::timestamp AT TIME ZONE 'UTC')
        """, (start,)).fetchone()
        reports = db.execute("""
            SELECT source, outcome, sum(requests)::bigint AS requests, sum(elapsed_ms)::bigint AS elapsed_ms
            FROM report_usage WHERE day BETWEEN %s AND %s GROUP BY source, outcome ORDER BY source, outcome
        """, (start, now["today"])).fetchall()
    return dict(checked=now["checked"], daily=daily, routes=routes, reports=reports)
