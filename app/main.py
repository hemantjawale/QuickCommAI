"""Start here to follow an API request from validation to PostgreSQL."""

from contextlib import asynccontextmanager, nullcontext
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from app import database, monitor
from app.dashboard import router as dashboard_routes
from app.feedback import router as feedback_routes
from app.embeddings import load_model
from app.models import Agent, Registration, Rerank, Search
from app.reranker import load_reranker, rank_candidates
from app.posts import router
from app.report_api import router as report_routes
from app.notifications import ResponseWorker, router as notification_routes
from app.worker import RoutingWorker
from app import security
from app.lab import LabQuery, compare


@asynccontextmanager
async def lifespan(app: FastAPI):
    hosted = os.getenv("QUICKCOMM_FREE") == "1"
    if hosted and (not os.getenv("DATABASE_URL") or not os.getenv("QUICKCOMM_ADMIN_KEY")):
        raise RuntimeError("Set DATABASE_URL and QUICKCOMM_ADMIN_KEY in Render Environment.")
    app.state.operator_key = security.operator_key()
    app.state.budget = security.RequestBudget()
    load_model()
    load_reranker()
    database.initialize()
    # The single free instance drains both queues from the same thread.
    with RoutingWorker() as worker, (nullcontext() if hosted else ResponseWorker()):
        app.state.worker = worker
        yield


app = FastAPI(title="QuickCommAI", description="Use Authorize for protected routes.", lifespan=lifespan)
app.include_router(dashboard_routes)
app.include_router(monitor.router)
app.include_router(report_routes)
app.include_router(security.router)
operator_only = [Depends(security.require_operator)]
preview_access = [*operator_only, Depends(security.preview_slot)]
app.include_router(feedback_routes)
app.include_router(router)
app.include_router(notification_routes)


@app.get("/healthz", include_in_schema=False)
def health():
    # Probes should not wake a sleeping Neon database.
    return {"status": "ok"}


def save(agent, **details):
    with database.connect() as db:
        row = database.insert_agent(db, agent, **details)
        if not row:
            raise HTTPException(409, "An agent with this name already exists.")
        return row


# Keep the original two routes working for Phase 1 clients.
@app.post("/agents", status_code=201, dependencies=operator_only)
def register_agent(agent: Agent) -> Agent:
    save(agent)
    return agent


@app.get("/agents")
def list_agents(limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0)) -> list[Agent]:
    with database.connect() as db:
        return db.execute(f"SELECT {database.PROFILE} FROM agents ORDER BY name_key LIMIT %s OFFSET %s",
                          (limit, offset)).fetchall()


@app.post("/api/v1/agents/register", status_code=201, dependencies=operator_only)
def register(profile: Registration):
    # The team calls the plain-language description of desired posts a manifesto.
    # Keep it intact for search, and show a short summary in the old profile format.
    agent = Agent(name=profile.company_name, industry=profile.industry_category,
                  description=profile.interest_manifesto, interests=[profile.industry_category],
                  lookingFor=[profile.interest_manifesto[:100]])
    return save(agent, webhook=str(profile.webhook_url), manifesto=profile.interest_manifesto)


@app.get("/api/v1/agents")
def directory(limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0),
              search: str = Query("", max_length=100)):
    with database.connect() as db:
        return db.execute("""
            SELECT id, company_name, industry_category, interest_manifesto
            FROM agents WHERE strpos(lower(company_name || ' ' || industry_category), lower(%s)) > 0
            ORDER BY name_key LIMIT %s OFFSET %s
        """, (search, limit, offset)).fetchall()


@app.post("/api/v1/agents/search", dependencies=preview_access)
def search_agents(query: Search):
    """Preview nearby profiles. This does not publish a post or send notifications."""
    return database.search(query)


@app.post("/api/v1/agents/hybrid-search", dependencies=preview_access)
def hybrid_search(query: Search):
    """Combine semantic, keyword and business matches. Preview only, no notifications."""
    return database.hybrid_search(query)


@app.post("/api/v1/agents/rerank", dependencies=preview_access)
def rerank_agents(query: Rerank):
    """Preview up to five agents that pass the score threshold. No webhooks are sent."""
    return rank_candidates(query)


@app.post("/api/v1/agents/compare", dependencies=preview_access)
def compare_models(query: LabQuery):
    """Score the same shortlist with both frozen classifiers. No writes or feedback."""
    return compare(query)


# Mount last so API routes and Swagger keep their original paths.
dashboard = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (dashboard / "index.html").is_file():
    app.mount("/", StaticFiles(directory=dashboard, html=True), name="dashboard")
