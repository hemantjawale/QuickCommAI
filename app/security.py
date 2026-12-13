"""Local operator access, agent identity and a per-process request budget."""

from collections import defaultdict, deque
from hashlib import sha256
import hmac
import os
from pathlib import Path
import secrets
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Security
from fastapi.security import APIKeyHeader

from app import database

router = APIRouter(prefix="/api/v1/agents", tags=["Operator"])
header = APIKeyHeader(name="X-API-Key", auto_error=False)


def operator_key():
    # Keep the local operator key outside Git. Tests use an environment override.
    key = os.getenv("QUICKCOMM_ADMIN_KEY")
    if key is None:
        path = Path(__file__).resolve().parents[1] / ".local" / "admin.key"
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            with path.open("x", encoding="ascii") as file:
                file.write(secrets.token_urlsafe(32))
        key = path.read_text(encoding="ascii").strip()
    if len(key) < 32 or not key.isascii() or not key.isprintable() or key.strip() != key:
        raise ValueError("Use a random printable operator key of at least 32 characters.")
    return key


class RequestBudget:
    """Allow 30 protected writes per identity in any rolling minute."""

    def __init__(self):
        self.times = defaultdict(deque)
        self.lock = Lock()

    def check(self, identity):
        with self.lock:
            now = monotonic()
            recent = self.times[identity]
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= 30:
                raise HTTPException(429, "Request limit reached.", headers={
                    "Retry-After": str(int(recent[0] + 60 - now) + 1)})
            recent.append(now)


def authenticate(request: Request, key: str | None = Security(header)) -> UUID | None:
    # None is reserved for the authenticated operator. Missing keys always fail.
    if not key or not key.isascii():
        raise HTTPException(401, "An API key is required.")
    identity = None
    if not hmac.compare_digest(key, request.app.state.operator_key):
        with database.connect() as db:
            agent = db.execute("SELECT id FROM agents WHERE active AND api_key_hash = %s",
                               (sha256(key.encode()).hexdigest(),)).fetchone()
        if not agent:
            raise HTTPException(401, "Invalid or inactive key.")
        identity = agent["id"]
    if request.method != "GET":
        request.app.state.budget.check(identity)
    return identity


Identity = Annotated[UUID | None, Depends(authenticate)]


def require_operator(identity: Identity):
    if identity is not None:
        raise HTTPException(403, "Operator access required.")


# Leave capacity for the routing worker even if several previews arrive together.
preview_slots = BoundedSemaphore(1 if os.getenv("QUICKCOMM_FREE") == "1" else 2)


def preview_slot():
    if not preview_slots.acquire(blocking=False):
        raise HTTPException(429, "Preview capacity is busy.", headers={"Retry-After": "1"})
    try:
        yield
    finally:
        preview_slots.release()


def require_owner(identity, agent_id):
    if identity is not None and identity != agent_id:
        raise HTTPException(403, "This key belongs to another agent.")


@router.post("/{agent_id}/rotate-key", dependencies=[Depends(require_operator)])
def rotate(agent_id: UUID, response: Response):
    """Issue an agent key once. Replacing it invalidates the previous key."""
    key = secrets.token_urlsafe(32)
    with database.connect() as db:
        row = db.execute("UPDATE agents SET api_key_hash = %s WHERE id = %s AND active RETURNING id",
                         (sha256(key.encode()).hexdigest(), agent_id)).fetchone()
        if not row:
            raise HTTPException(404, "Active agent not found.")
    response.headers["Cache-Control"] = "no-store"
    return {"agent_id": agent_id, "api_key": key}
