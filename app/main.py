"""Start here to see what happens when someone calls our API."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pymongo.errors import DuplicateKeyError

from app.database import connect, seed_agents
from app.models import Agent


@asynccontextmanager
async def lifespan(app: FastAPI):
    # MongoDB groups documents into collections, much like folders hold files.
    # Our database is called agentsphere and its collection is called agents.
    with connect() as client:
        # Tests supply a separate database name to keep your profiles safe.
        database = client[os.getenv("MONGO_DATABASE", "agentsphere")]
        app.state.agents = database.agents
        seed_agents(app.state.agents)
        yield  # Serve requests until shutdown, then close the connection.


app = FastAPI(title="AgentSphere", description="Phase 1 · Simulated agent profiles", lifespan=lifespan)


@app.post("/agents", status_code=201)
def register_agent(agent: Agent) -> Agent:
    # FastAPI checks the input against the Agent model before this function runs.
    try:
        app.state.agents.insert_one(agent.document())
    except DuplicateKeyError:
        raise HTTPException(409, "An agent with this name already exists.") from None
    return agent


@app.get("/agents")
def list_agents() -> list[Agent]:
    # Hide MongoDB's internal key and show the agents in a predictable order.
    return list(app.state.agents.find({}, {"_id": 0}).sort("_id", 1))
