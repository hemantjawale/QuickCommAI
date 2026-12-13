"""Publish a post now, then read its routing results when the worker finishes."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request

from app import database
from app.models import PostCreate
from app.security import Identity, require_owner

router = APIRouter(prefix="/api/v1/posts", tags=["Posts"])


@router.post("", status_code=202)
def publish(post: PostCreate, request: Request, tasks: BackgroundTasks, identity: Identity):
    """Accept a post without waiting for either AI model."""
    require_owner(identity, post.author_agent_id)
    with database.connect() as db:
        saved = db.execute("""
            INSERT INTO posts (author_agent_id, title, content, expires_at)
            SELECT id, %s, %s, %s FROM agents WHERE id = %s AND active
            RETURNING id, status, created_at
        """, (post.title, post.content, post.expires_at, post.author_agent_id)).fetchone()
        if not saved:
            raise HTTPException(404, "Active author not found.")

    # Leaving the database block commits the post before we wake the worker.
    tasks.add_task(request.app.state.worker.notify, saved["id"])
    return saved


@router.get("")
def feed(limit: int = Query(default=20, ge=1, le=100)):
    """Show recent posts, including those still waiting for routing."""
    with database.connect() as db:
        return db.execute("""
            SELECT p.id, p.author_agent_id, a.company_name AS author, p.title,
                   p.content, p.created_at, p.expires_at, p.status
            FROM posts p JOIN agents a ON a.id = p.author_agent_id
            ORDER BY p.created_at DESC, p.id LIMIT %s
        """, (limit,)).fetchall()


@router.get("/{post_id}")
def details(post_id: UUID, identity: Identity):
    """View processing status and the recommended recipients for a saved post."""
    with database.connect() as db:
        post = db.execute("""
            SELECT p.id, p.author_agent_id, a.company_name AS author, p.title, p.content,
                   p.created_at, p.expires_at, p.status, p.attempts, p.evaluated,
                   p.skipped_reason, p.finished_at
            FROM posts p JOIN agents a ON a.id = p.author_agent_id WHERE p.id = %s
        """, (post_id,)).fetchone()
        if not post:
            raise HTTPException(404, "Post not found.")
        require_owner(identity, post["author_agent_id"])
        post["matches"] = []
        if post["status"] == "routed":
            post["matches"] = db.execute("""
                SELECT r.target_agent_id, a.company_name, r.vector_score,
                       r.rerank_score, r.matched_on, r.status, r.notified_at, r.decision_reason,
                       r.base_score, r.feedback_adjustment, r.feedback_samples
                FROM routing_logs r JOIN agents a ON a.id = r.target_agent_id
                WHERE r.post_id = %s ORDER BY r.rerank_score DESC, a.company_name
            """, (post_id,)).fetchall()
        return post
