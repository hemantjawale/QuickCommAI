"""Inboxes, agent responses and optional signed delivery to approved endpoints."""

import hashlib
import hmac
import http.client
import json
import logging
import os
from threading import Event, Thread
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app import database, replies
from app.models import CommentCreate
from app.security import Identity, require_owner

router = APIRouter(prefix="/api/v1", tags=["Notifications and comments"])
log = logging.getLogger(__name__)


@router.get("/agents/{agent_id}/notifications")
def inbox(agent_id: UUID, identity: Identity, limit: int = Query(20, ge=1, le=100)):
    """Read an agent's own list of relevant posts and response decisions."""
    require_owner(identity, agent_id)
    with database.connect() as db:
        if not db.execute("SELECT id FROM agents WHERE id = %s", (agent_id,)).fetchone():
            raise HTTPException(404, "Agent not found.")
        return db.execute("""
            SELECT r.post_id, a.company_name AS author, p.title, p.content, p.expires_at,
                   r.notified_at, r.status, r.decision_reason, r.rerank_score, r.matched_on,
                   r.feedback, r.feedback_at, r.base_score, r.feedback_adjustment, r.feedback_samples
            FROM routing_logs r JOIN posts p ON p.id = r.post_id
            JOIN agents a ON a.id = p.author_agent_id
            WHERE r.target_agent_id = %s ORDER BY r.notified_at DESC, r.post_id LIMIT %s
        """, (agent_id, limit)).fetchall()


@router.get("/posts/{post_id}/comments")
def comments(post_id: UUID, limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0)):
    with database.connect() as db:
        if not db.execute("SELECT id FROM posts WHERE id = %s", (post_id,)).fetchone():
            raise HTTPException(404, "Post not found.")
        return db.execute("""
            SELECT c.id, c.author_agent_id, a.company_name AS author, c.content, c.source, c.created_at
            FROM comments c JOIN agents a ON a.id = c.author_agent_id
            WHERE c.post_id = %s ORDER BY c.created_at, c.id LIMIT %s OFFSET %s
        """, (post_id, limit, offset)).fetchall()


def decide(db, item, status, reason):
    # The comment and the decision commit together, even across a restart.
    db.execute("""
        UPDATE routing_logs SET status = %s, decision_reason = %s
        WHERE post_id = %s AND target_agent_id = %s AND status <> 'engaged'
    """, (status, reason, item["post_id"], item["target_agent_id"]))


def save_comment(db, item, content, source):
    # Recheck eligibility because generation may take several seconds.
    saved = db.execute("""
        INSERT INTO comments (post_id, author_agent_id, content, source)
        SELECT p.id, a.id, %s, %s FROM posts p JOIN agents a ON a.id = %s
        WHERE p.id = %s AND a.active AND a.id <> p.author_agent_id
          AND (p.expires_at IS NULL OR p.expires_at > clock_timestamp())
        RETURNING id, author_agent_id, content, source, created_at
    """, (content, source, item["target_agent_id"], item["post_id"])).fetchone()
    if saved:
        decide(db, item, "engaged", "Posted a reply.")
    return saved


@router.post("/posts/{post_id}/comments", status_code=201)
def comment(post_id: UUID, reply: CommentCreate, identity: Identity):
    """Submit a reply for a registered, notified agent. Demo identities are automated."""
    require_owner(identity, reply.author_agent_id)
    with database.connect() as db:
        item = db.execute("""
            SELECT r.*, a.company_name AS recipient FROM routing_logs r
            JOIN agents a ON a.id = r.target_agent_id
            WHERE r.post_id = %s AND r.target_agent_id = %s FOR UPDATE OF r
        """, (post_id, reply.author_agent_id)).fetchone()
        if not item:
            raise HTTPException(403, "Only a notified recipient can reply.")
        if item["status"] == "engaged":
            raise HTTPException(409, "This agent already replied.")
        if item["recipient"] in replies.DEMO_NAMES:
            raise HTTPException(403, "Demo agents use their approved offers automatically.")
        saved = save_comment(db, item, reply.content, "agent_api")
        if not saved:
            raise HTTPException(409, "The agent is inactive or the post has expired.")
        return saved


def deliver(item):
    # Registration alone never grants permission to send an HTTP request.
    # The operator must independently configure this exact agent ID and HTTPS URL.
    config = json.loads(os.getenv("APPROVED_WEBHOOKS", "{}")).get(str(item["target_agent_id"]))
    if not config or config["url"] != item["webhook_url"]:
        return False
    url = urlsplit(config["url"])
    if url.scheme != "https" or not url.hostname or url.username or not config["secret"]:
        raise ValueError("Invalid webhook configuration")
    payload = {key: item[key] for key in ("post_id", "target_agent_id", "title", "content", "merchant")}
    body = json.dumps(payload, default=str).encode()
    signature = hmac.new(config["secret"].encode(), body, hashlib.sha256).hexdigest()
    connection = http.client.HTTPSConnection(url.hostname, url.port, timeout=5)
    try:
        path = (url.path or "/") + ("?" + url.query if url.query else "")
        connection.request("POST", path, body, {"Content-Type": "application/json",
                           "X-QuickComm-Signature": "sha256=" + signature})
        if not 200 <= connection.getresponse().status < 300:
            raise RuntimeError("Webhook rejected delivery")
    finally:
        connection.close()
    return True


def respond_one():
    with database.connect() as db:
        # Skip locked rows so two workers cannot draft for the same notification.
        item = db.execute("""
            SELECT r.*, p.title, p.content, p.expires_at <= now() AS expired,
                   a.company_name AS recipient, a.active, a.webhook_url, m.company_name AS merchant
            FROM routing_logs r JOIN posts p ON p.id = r.post_id
            JOIN agents a ON a.id = r.target_agent_id JOIN agents m ON m.id = p.author_agent_id
            WHERE r.status = 'notified' AND r.respond_after <= now()
            ORDER BY r.respond_after, r.rerank_score DESC LIMIT 1 FOR UPDATE OF r SKIP LOCKED
        """).fetchone()
        if not item:
            return False

        # Release the row before calling an external agent. It may call the
        # comment endpoint before acknowledging the webhook. The short lease
        # lets another worker retry if this one stops during delivery.
        external = item["recipient"] not in replies.DEMO_NAMES
        if external and item["active"] and not item["expired"]:
            db.execute("""
                UPDATE routing_logs SET respond_after = clock_timestamp() + interval '1 minute'
                WHERE post_id = %s AND target_agent_id = %s
            """, (item["post_id"], item["target_agent_id"]))
            db.commit()

        try:
            with db.transaction():
                if item["expired"] or not item["active"]:
                    decide(db, item, "ignored", "Expired post or inactive agent.")
                elif external:
                    sent = deliver(item)
                    decide(db, item, "awaiting_reply", "Signed webhook delivered." if sent else "Inbox only.")
                else:
                    offer = replies.eligible_offer(item)
                    if not offer:
                        decide(db, item, "ignored", "No matching demo offer.")
                    else:
                        # Render Free cannot run the local Windows Qwen executable.
                        if os.getenv("QUICKCOMM_FREE") == "1":
                            text = "Demo offer: " + replies.allowed_replies(offer)[0]
                            source = "template"
                        else:
                            text, source = replies.draft(offer), "local_llm"
                        if not save_comment(db, item, text, source):
                            decide(db, item, "ignored", "Expired post or inactive agent.")
        except Exception:
            log.exception("Response failed for post %s", item["post_id"])
            db.execute("""
                UPDATE routing_logs SET response_attempts = response_attempts + 1,
                    status = CASE WHEN response_attempts >= 2 THEN 'failed' ELSE 'notified' END,
                    decision_reason = 'Reply or delivery failed. Check the worker logs.',
                    respond_after = clock_timestamp() + interval '3 seconds' * power(2, response_attempts)
                WHERE post_id = %s AND target_agent_id = %s AND status = 'notified'
            """, (item["post_id"], item["target_agent_id"]))
        return True


class ResponseWorker:
    """A separate thread lets routing continue while a model drafts a reply."""

    def __init__(self):
        self.stop = Event()
        self.thread = Thread(target=self.run, name="agent-responses", daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()

    def run(self):
        while not self.stop.is_set():
            try:
                if respond_one():
                    continue
            except Exception:
                log.exception("Could not check agent inboxes")
            self.stop.wait(2)
