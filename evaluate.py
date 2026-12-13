"""Run offline quality and scale checks in a disposable PostgreSQL schema."""

from contextlib import contextmanager
import json
from math import ceil
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from psycopg import sql

from app import database
from app.models import Rerank
from app.reranker import rank_candidates

# Hand-labelled examples for a demo, not a representative customer dataset.
# The desired recipients are companies that could act on the opportunity.
PAYMENTS = ["PhonePe", "Paytm", "HDFC Bank"]
CASES = [
    ("Swiggy", "Diwali discounts on food delivery orders", PAYMENTS),
    ("Swiggy", "5% off all deliveries on Diwali.", PAYMENTS),
    ("Flipkart", "Weekend shopping sale on electronics", PAYMENTS),
    ("MakeMyTrip", "Hotel discounts on weekend bookings", PAYMENTS),
    ("Bajaj Auto", "Electric scooter launch", ["HDFC Bank"]),
    ("HDFC Bank", "Car financing", ["Bajaj Auto", "Ather Energy"]),
    ("HDFC Bank", "Loans for electric scooters", ["Bajaj Auto", "Ather Energy"]),
    ("Airtel", "Airline discounts on domestic flights", ["MakeMyTrip"]),
    ("Flipkart", "New EV charging stations for electric scooters", ["Ather Energy"]),
    ("Swiggy", "Delivery delays due to rain", []),
    ("Swiggy", "Food delivery discounts cancelled", []),
    ("Airtel", "Lunar eclipse tonight", []),
]


@contextmanager
def isolated():
    # Only this command's Python process uses the temporary schema.
    schema = sql.Identifier("benchmark_" + uuid4().hex)
    connect = database.connect
    with connect() as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))

    def temporary_connection():
        db = connect()
        db.execute(sql.SQL("SET search_path TO {}, public").format(schema))
        return db

    try:
        with patch.object(database, "connect", temporary_connection):
            database.initialize()
            yield
    finally:
        with connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def measure_quality(ids):
    correct = returned = expected = 0
    cases = []
    for author, text, labels in CASES:
        result = rank_candidates(Rerank(text=text, author_agent_id=ids[author]))
        names = [m["company_name"] for m in result["matches"]]
        correct += len(set(names) & set(labels))
        returned += len(names)
        expected += len(labels)
        cases.append({"post": text, "author": author, "expected": labels, "actual": names})
    return {"correct": correct, "returned": returned, "expected": expected,
            "precision": round(correct / max(returned, 1), 3),
            "recall": round(correct / expected, 3),
            "f1": round(2 * correct / (expected + returned), 3), "cases": cases}


def grow_to(size):
    # Add noise to copies of the ten profiles. This tests retrieval cost, not quality.
    rng = np.random.default_rng(size)
    with database.connect() as db:
        profiles = db.execute("""
            SELECT industry_category, interest_manifesto, interest_embedding::text AS vector
            FROM agents ORDER BY name_key LIMIT 10
        """).fetchall()
        count = db.execute("SELECT count(*) AS n FROM agents").fetchone()["n"]
        with db.cursor().copy("""
            COPY agents (company_name, name_key, industry_category, description, interests,
                         looking_for, interest_manifesto, interest_embedding) FROM STDIN
        """) as copy:
            for i in range(count, size):
                row = profiles[i % 10]
                vector = np.array(json.loads(row["vector"])) + rng.normal(0, 0.018, 384)
                name = f"zz-demo-{i}"
                copy.write_row((name, name, row["industry_category"], "Demo", ["Demo"], ["Demo"],
                                row["interest_manifesto"], json.dumps(vector.round(6).tolist())))
        db.execute("ANALYZE agents")


def timings(ids, runs=20):
    times = []
    for i in range(runs + 1):
        author, text, _ = CASES[i % len(CASES)]
        query = Rerank(text=text, author_agent_id=ids[author])
        start = perf_counter()
        rank_candidates(query)
        if i:  # Skip one warm-up at each scale.
            times.append((perf_counter() - start) * 1000)
    return {"runs": runs, "median_ms": round(median(times), 1),
            "p95_ms": round(sorted(times)[ceil(0.95 * runs) - 1], 1),
            "max_ms": round(max(times), 1)}


if __name__ == "__main__":
    with isolated():
        with database.connect() as db:
            agents = {r["company_name"]: r["id"] for r in db.execute("SELECT id, company_name FROM agents")}
        results = {"quality": measure_quality(agents), "routing": {}}
        for size in (10, 1000, 10000):
            grow_to(size)
            results["routing"][size] = timings(agents)
        print(json.dumps(results, indent=2))
