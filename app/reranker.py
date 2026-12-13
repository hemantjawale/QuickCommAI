"""Read a post and each candidate profile together before recommending a match."""

from functools import cache
from pathlib import Path
import re

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from app import database, feedback, opportunities
from app.models import Search
from app.compatibility import RULES
from app.embeddings import HOSTED, conserve_memory, download_files, embed, run_model

MODEL = Path(__file__).resolve().parents[1] / ".local" / "reranker"
BASE = ("https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2/"
        "resolve/233902d25c440f23af6f7d6e94d2946bac0bee0a/")
FILES = {
    "onnx/model_quint8_avx2.onnx": "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}


@cache
def load_reranker():
    download_files(MODEL, BASE, FILES)
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    conserve_memory(options)
    # The quantized weights reduce CPU work during the 50-candidate pass.
    model = ort.InferenceSession(str(MODEL / "model_quint8_avx2.onnx"), options,
                                 providers=["CPUExecutionProvider"])
    return tokenizer, model


def score_pairs(pairs):
    tokenizer, model = load_reranker()
    # Small batches keep memory bounded even when profiles and posts are long.
    batch = 1 if HOSTED and any(len(a) + len(b) > 480 for a, b in pairs) else 8
    for start in range(0, len(pairs), batch):
        tokens = tokenizer.encode_batch(pairs[start:start + batch])
        inputs = {
            "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": np.array([t.attention_mask for t in tokens], dtype=np.int64),
            "token_type_ids": np.array([t.type_ids for t in tokens], dtype=np.int64),
        }
        # Sigmoid turns the model's raw outputs into scores between 0 and 1.
        # This does not tell us the probability that a company will reply.
        logits = run_model(model, inputs)[0].flatten()
        yield from (1 / (1 + np.exp(-logits))).tolist()


def rank_candidates(query, embedding=None):
    # Share one routing pipeline between the preview and the background worker.
    shortlist = Search(text=query.text, author_agent_id=query.author_agent_id,
                       excluded_industries=query.excluded_industries, limit=50)
    if embedding is None:
        embedding = embed(query.text)
    candidates = database.hybrid_search(shortlist, include_profiles=True, embedding=embedding)
    history = feedback.history(candidates, embedding) if query.use_feedback else {}
    return rerank(query, candidates, history, embedding)


def withdrawn(text):
    return bool(re.search(r"\b(cancelled|canceled|expired|withdrawn|no longer available)\b",
                          text, re.IGNORECASE))


def score_candidates(query, candidates, history, embedding=None):
    # Training needs every candidate, including those below the live cutoff.
    questions = []
    for row in candidates:
        prompts = {"original post": query.text}
        # A discount post might never mention a bank. Only ask about payment
        # partners when the post AND the profile already passed that rule.
        for rule in RULES:
            if rule["reason"] in row["business_reasons"]:
                prompts.update({q: q for q in rule["partner_queries"]})
        # Only live routing and its preview use request-specific probes.
        # Offline classifier features must stay consistent with training.
        if embedding is not None:
            name = row["company_name"]
            skill = opportunities.match(query.text, name, embedding)
            if skill:
                probe = opportunities.PROBES.get(name, opportunities.PROBES.get(skill.topic, skill.topic))
                prompts["Requested service: " + skill.topic] = probe
        questions.append(prompts)

    pairs = [(text, row["interest_manifesto"])
             for row, prompts in zip(candidates, questions) for text in prompts.values()]
    scores = iter(score_pairs(pairs))
    ranked = []
    for row, prompts in zip(candidates, questions):
        checks = {name: next(scores) for name in prompts}
        direct = checks["original post"]
        # For complementary partners, mix capability with evidence from this post.
        # These weights are demo settings. They have not been learned from feedback.
        context = min(1.0, max(direct, row["similarity"]))
        winner, final = "original post", direct
        for name, capability in checks.items():
            if name == "original post":
                continue
            partner_score = 0.75 * capability + 0.25 * context
            if partner_score > final:
                winner, final = name, partner_score
        # Apply the adjustment before filtering so a close call can change.
        scores_for_agent = feedback.personalize(final, history.get(row["id"], {}))
        result = {k: v for k, v in row.items() if k != "interest_manifesto"}
        result.update(scores_for_agent, matched_on=winner, checks=checks)
        ranked.append(result)

    # Python's stable sort keeps the Phase 3 order for tied model scores.
    ranked.sort(key=lambda row: -row["final_score"])
    return ranked


def rerank(query, candidates, history, embedding=None):
    # Treat explicit withdrawals conservatively until posts have expiry metadata.
    if withdrawn(query.text):
        return {"evaluated": 0, "threshold": query.threshold, "passed": 0, "matches": [],
                "skipped": "The post mentions a cancellation, withdrawal or expiry."}

    ranked = [row for row in score_candidates(query, candidates, history, embedding)
              if row["final_score"] >= query.threshold]
    return {"evaluated": len(candidates), "threshold": query.threshold,
            "passed": len(ranked), "matches": ranked[:query.limit]}
