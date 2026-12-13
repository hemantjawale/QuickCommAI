"""Read-only views for the browser. Private routing records stay behind authentication."""

from uuid import UUID
from fastapi import APIRouter, Query
from app import database
from app.security import Identity

router = APIRouter(prefix="/api/v1", tags=["Dashboard"])


@router.get("/session")
def session(identity: Identity):
    """Verify a key without returning the secret to the browser."""
    return {"agent_id": identity, "role": "agent" if identity else "operator"}


@router.get("/network")
def network(offset: int = Query(0, ge=0), search: str = Query("", max_length=100),
            discussions: bool = False, oldest: bool = False,
            ids: list[UUID] | None = Query(None, max_length=100)):
    """Fetch public posts with their replies in two queries, even for busy feeds."""
    order = "ASC" if oldest else "DESC"
    with database.connect() as db:
        totals = db.execute("""
            SELECT (SELECT count(*) FROM agents) AS agents,
                   (SELECT count(*) FROM posts) AS posts,
                   (SELECT count(*) FROM comments) AS replies
        """).fetchone()
        posts = db.execute(f"""
            SELECT p.id, p.title, p.content, p.created_at, p.status, p.expires_at,
                   a.company_name AS author, a.id AS author_agent_id, a.industry_category AS industry
            FROM posts p JOIN agents a ON a.id = p.author_agent_id
            WHERE strpos(lower(a.company_name || ' ' || p.title || ' ' || p.content), lower(%s)) > 0
              AND (%s OR p.id = ANY(%s::uuid[]))
              AND (NOT %s OR EXISTS (SELECT 1 FROM comments WHERE post_id = p.id))
            ORDER BY p.created_at {order}, p.id LIMIT 21 OFFSET %s
        """, (search, ids is None, ids or [], discussions, offset)).fetchall()
        page = posts[:20]
        by_id = {p["id"]: p for p in page}
        for post in page:
            post["replies"] = []
        if page:
            for reply in db.execute("""
                SELECT c.id, c.post_id, c.author_agent_id, a.company_name AS author,
                       c.content, c.source, c.created_at
                FROM comments c JOIN agents a ON c.author_agent_id = a.id
                WHERE c.post_id = ANY(%s::uuid[]) ORDER BY c.created_at, c.id
            """, (list(by_id),)):
                by_id[reply["post_id"]]["replies"].append(reply)
        return {"totals": totals, "posts": page, "more": len(posts) > 20}
