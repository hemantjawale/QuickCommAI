"""Additional evidence for the offline precision experiment on demo profiles."""

from functools import cache
import json
import re

import numpy as np

from app.embeddings import embed
from app.ml.relevance_features import FEATURES, ROOT

CONTEXT = ["same_industry", "request", "closed", "status_update",
           "provides", "wants", "provides_gap", "wants_gap"]
COLUMNS = FEATURES + CONTEXT
OUTPUT = ROOT / "benchmarks" / "precision_model.json"

# These hints are inputs to the model. A shared industry or a mention of an
# outage alone should never automatically block a legitimate collaboration.
REQUEST = re.compile(r"\b(need(?:s|ed)?|want(?:s|ed)?|seek(?:ing)?|looking for|"
                     r"required?|who can|can a|invited|partner wanted)\b", re.I)
CLOSED = re.compile(r"\b(closed|ended|over|stopped|scrapped|suspended|postponed|"
                    r"called off|on hold|no more|no longer|discontinued|expired|"
                    r"cancelled|canceled|withdrawn|will not|won't|paused)\b", re.I)
STATUS = re.compile(r"\b(delays?|delayed|late|outage|restored|maintenance|downtime|"
                    r"resumed|back online|last (?:year|quarter|month)|report|"
                    r"internal|employees?|staff update|congratulations|hiring|vacancy)\b", re.I)


@cache
def profiles():
    # Embed each company's services separately from its desired opportunities.
    data = json.loads((ROOT / "app" / "agents.json").read_text(encoding="utf8"))
    return {r["name"].casefold(): (r["industry"],
                                   embed(r["description"] + " " + ", ".join(r["interests"])),
                                   embed(", ".join(r["lookingFor"]))) for r in data}


def augment(text, author, candidates, directory=None):
    if not candidates:
        return []
    if directory is None:
        directory = profiles()
    industry = directory[author.casefold()][0]
    post = np.array(embed(text))
    hints = [int(bool(pattern.search(text))) for pattern in (REQUEST, CLOSED, STATUS)]
    rows = []
    for candidate in candidates:
        sector, services, interests = directory[candidate["name"].casefold()]
        rows.append([int(sector == industry), *hints,
                     float(post @ services), float(post @ interests)])
    best_service = max(row[-2] for row in rows)
    best_interest = max(row[-1] for row in rows)
    return [{**candidate, "values": candidate["values"] + row +
             [row[-2] - best_service, row[-1] - best_interest]}
            for candidate, row in zip(candidates, rows, strict=True)]
