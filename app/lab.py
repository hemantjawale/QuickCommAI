"""Read-only model comparison. No training dependencies or database setup."""

from functools import cache, lru_cache
import json
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import database, reranker
from app.embeddings import embed
from app.ml.precision_features import COLUMNS, OUTPUT, augment
from app.ml.inference import MODEL, guarded_selection, predict, select
from app.ml.relevance_features import features


class LabQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    author_agent_id: UUID
    text: str = Field(min_length=1, max_length=2000)


@cache
def models():
    return tuple(json.loads(path.read_text(encoding="utf8")) for path in (MODEL, OUTPUT))


@lru_cache(maxsize=512)
def profile_vectors(services, interests):
    # Cache only public profile text, never an operator's drafts.
    return embed(services), embed(interests)


def compare(query):
    with database.connect() as db:
        author = db.execute("SELECT company_name, industry_category FROM agents WHERE id=%s AND active",
                            (query.author_agent_id,)).fetchone()
    if not author:
        raise HTTPException(404, "Select an active publisher.")
    rows = features(query.text, query.author_agent_id)
    directory = {author["company_name"].casefold(): (author["industry_category"],)}
    if rows:
        with database.connect() as db:
            profiles = db.execute("""
                SELECT name_key, industry_category, description, interests, looking_for
                FROM agents WHERE active AND name_key = ANY(%s)
            """, ([r["name"].casefold() for r in rows],)).fetchall()
        if len(profiles) != len(rows):
            raise HTTPException(409, "The directory changed. Run the preview again.")
        for p in profiles:
            vectors = profile_vectors(p["description"] + " " + ", ".join(p["interests"]),
                                      ", ".join(p["looking_for"]))
            directory[p["name_key"]] = (p["industry_category"], *vectors)

    old, new = models()
    scores = [predict(old, r["values"]) for r in rows]
    previous = select(rows, scores, old["cutoff"])
    # A fallback is eligible only for explicit requests. The UI applies it
    # after the adjustable cutoff, respecting the same five-agent cap.
    _, protected = guarded_selection(query.text, [], [], new["cutoff"], previous)
    enriched = augment(query.text, author["company_name"], rows, directory)
    candidates = []
    for row, score in zip(enriched, scores, strict=True):
        values = row["values"]
        # Each term is an additive contribution to the logistic log-odds.
        terms = [x * w for x, w in zip(values, new["weights"], strict=True)]
        candidates.append({"name": row["name"], "old": score, "score": predict(new, values, COLUMNS),
                           "terms": terms})
    return {"author": author["company_name"], "text": query.text, "withdrawn": reranker.withdrawn(query.text),
            "oldCutoff": old["cutoff"], "cutoff": new["cutoff"], "protected": protected,
            "previous": previous, "candidates": candidates}
