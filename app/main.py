"""Start here to follow an API request from validation to PostgreSQL."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app import database
from app.feedback import router as feedback_routes
from app.embeddings import load_model
from app.models import Agent, Registration, Rerank, Search
from app.reranker import load_reranker, rank_candidates
from app.posts import router
from app.notifications import ResponseWorker, router as notification_routes
from app.worker import RoutingWorker


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_model()
    load_reranker()
    database.initialize()
    with RoutingWorker() as worker, ResponseWorker():
        app.state.worker = worker
        yield


app = FastAPI(title="QuickCommAI", description="Phase 7 · Feedback and learning", lifespan=lifespan)
app.include_router(feedback_routes)
app.include_router(router)
app.include_router(notification_routes)


def save(agent, **details):
    with database.connect() as db:
        row = database.insert_agent(db, agent, **details)
        if not row:
            raise HTTPException(409, "An agent with this name already exists.")
        return row


# Keep the original two routes working for Phase 1 clients.
@app.post("/agents", status_code=201)
def register_agent(agent: Agent) -> Agent:
    save(agent)
    return agent


@app.get("/agents")
def list_agents() -> list[Agent]:
    with database.connect() as db:
        return db.execute(f"SELECT {database.PROFILE} FROM agents ORDER BY name_key").fetchall()


@app.post("/api/v1/agents/register", status_code=201)
def register(profile: Registration):
    # The team calls the plain-language description of desired posts a manifesto.
    # Keep it intact for search, and show a short summary in the old profile format.
    agent = Agent(name=profile.company_name, industry=profile.industry_category,
                  description=profile.interest_manifesto, interests=[profile.industry_category],
                  lookingFor=[profile.interest_manifesto[:100]])
    return save(agent, webhook=str(profile.webhook_url), manifesto=profile.interest_manifesto)


@app.get("/api/v1/agents")
def directory():
    with database.connect() as db:
        return db.execute("""
            SELECT id, company_name, industry_category, interest_manifesto
            FROM agents ORDER BY name_key
        """).fetchall()


@app.post("/api/v1/agents/search")
def search_agents(query: Search):
    """Preview nearby profiles. This does not publish a post or send notifications."""
    return database.search(query)


@app.post("/api/v1/agents/hybrid-search")
def hybrid_search(query: Search):
    """Combine semantic, keyword and business matches. Preview only, no notifications."""
    return database.hybrid_search(query)


@app.post("/api/v1/agents/rerank")
def rerank_agents(query: Rerank):
    """Preview up to five agents that pass the score threshold. No webhooks are sent."""
    return rank_candidates(query)
