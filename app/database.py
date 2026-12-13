"""Connect to the local database and add missing demo profiles."""

import json
import os
from pathlib import Path

from pymongo import MongoClient

from app.models import Agent

MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017")


def connect():
    # One client manages connections for all requests in this app.
    return MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)


def seed_agents(collection):
    # Read the file next to this module, even if Python runs from another folder.
    path = Path(__file__).with_name("agents.json")
    profiles = json.loads(path.read_text(encoding="utf-8"))
    for profile in profiles:
        document = Agent.model_validate(profile).document()
        # upsert creates a missing agent. $setOnInsert preserves existing profiles.
        collection.update_one(
            {"_id": document["_id"]}, {"$setOnInsert": document}, upsert=True
        )
