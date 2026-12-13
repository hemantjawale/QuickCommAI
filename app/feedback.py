"""Learn from similar notifications without changing the agent's original profile."""

import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app import database
from app.security import Identity, require_owner

router = APIRouter(prefix="/api/v1/agents", tags=["Feedback"])
MIN_SIMILARITY = 0.65
MAX_CHANGE = 0.10
PRIOR = 4  # Four neutral examples keep a single rating from dominating.


class Rating(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: Literal["useful", "irrelevant", "reset"]


@router.put("/{agent_id}/notifications/{post_id}/feedback")
def rate(agent_id: UUID, post_id: UUID, body: Rating, identity: Identity):
    """Replace one rating. Reset restores the automatic signal, if any."""
    require_owner(identity, agent_id)
    value = None if body.rating == "reset" else body.rating
    with database.connect() as db:
        row = db.execute("""
            UPDATE routing_logs SET feedback = %(value)s::text,
                feedback_at = CASE WHEN %(value)s::text IS NULL THEN NULL
                                   WHEN feedback = %(value)s::text THEN feedback_at ELSE now() END
            WHERE target_agent_id = %(agent)s AND post_id = %(post)s
            RETURNING post_id, target_agent_id, feedback, feedback_at
        """, {"agent": agent_id, "post": post_id, "value": value}).fetchone()
        if not row:
            raise HTTPException(404, "No notification for this agent and post.")
        return row


@router.get("/{agent_id}/engagement")
def engagement(agent_id: UUID, identity: Identity):
    """All-time counts. A reply and a rating can describe the same notification."""
    require_owner(identity, agent_id)
    with database.connect() as db:
        row = db.execute("""
            SELECT a.id, a.company_name, count(r.post_id) AS notifications,
                   count(*) FILTER (WHERE r.status = 'engaged') AS replies,
                   count(*) FILTER (WHERE r.status = 'ignored') AS ignored,
                   count(*) FILTER (WHERE r.feedback = 'useful') AS useful,
                   count(*) FILTER (WHERE r.feedback = 'irrelevant') AS irrelevant
            FROM agents a LEFT JOIN routing_logs r ON a.id = r.target_agent_id
            WHERE a.id = %s GROUP BY a.id
        """, (agent_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Agent not found.")
    row["engagement_rate"] = row["replies"] / row["notifications"] if row["notifications"] else None
    return row


def history(candidates, embedding):
    if not candidates:
        return {}
    # One query for the entire shortlist. LATERAL takes the newest 100 signals
    # separately for each agent. Compare posts, not company names or industries.
    with database.connect() as db:
        rows = db.execute("""
            SELECT agent_id,
                   count(*) FILTER (WHERE h.feedback = 'useful') AS useful,
                   count(*) FILTER (WHERE h.feedback = 'irrelevant') AS irrelevant,
                   count(*) FILTER (WHERE h.feedback IS NULL) AS replies
            FROM unnest(%s::uuid[]) AS agents_to_score(agent_id)
            CROSS JOIN LATERAL (
                SELECT post_id, feedback FROM routing_logs
                WHERE target_agent_id = agent_id AND (feedback IS NOT NULL OR status = 'engaged')
                ORDER BY notified_at DESC, post_id LIMIT 100
            ) h
            JOIN posts p ON p.id = h.post_id
            WHERE 1 - (p.post_embedding <=> %s::vector) >= %s
            GROUP BY agent_id
        """, ([r["id"] for r in candidates], json.dumps(embedding), MIN_SIMILARITY)).fetchall()
    return {r["agent_id"]: r for r in rows}


def personalize(base, signals):
    # Explicit ratings replace the weaker automatic reply signal. Silence,
    # missing offers and delivery failures do not imply disinterest.
    useful = signals.get("useful", 0)
    irrelevant = signals.get("irrelevant", 0)
    replies = signals.get("replies", 0)
    samples = useful + irrelevant + replies
    change = MAX_CHANGE * (useful - irrelevant + 0.5 * replies) / (PRIOR + samples)
    final = min(1.0, max(0.0, base + change))
    return {"base_score": base, "final_score": final, "feedback_adjustment": final - base,
            "feedback_samples": samples, "feedback_signals": {
                "useful": useful, "irrelevant": irrelevant, "unrated_replies": replies}}
