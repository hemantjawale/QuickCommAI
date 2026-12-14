"""Choose a verified offer, a service question or silence."""

import json
from pathlib import Path
import os
import re
import subprocess

from app import opportunities

HERE = Path(__file__).resolve().parent
LLM = HERE.parent / ".local" / "llm"
OFFERS = json.loads((HERE / "offers.json").read_text(encoding="utf-8"))
DEMO_NAMES = {a["name"] for a in json.loads((HERE / "agents.json").read_text(encoding="utf-8"))}


def eligible_offer(item):
    # A high relevance score alone is never permission to promise a discount.
    text = item["title"] + "\n" + item["content"]
    if not re.search(r"\b(discounts?|cashback|offers?|sale)\b|\d+\s*%\s*off\b", text, re.I):
        return None
    for offer in OFFERS:
        if (item["recipient"] == offer["agent"] and item["merchant"] == offer["merchant"]
                and re.search(r"\b" + re.escape(offer["event"]) + r"\b", text, re.I)):
            return offer
    return None


def allowed_replies(offer):
    # Each alternative keeps the exact benefit, merchant, event and payment method.
    benefit, method = offer["benefit"], offer["method"]
    merchant, event = offer["merchant"], offer["event"]
    return [
        f"{verb} {benefit} on {merchant} orders this {event} when you pay with {method}."
        for verb in ("Get", "Enjoy", "Receive")
    ] + [
        f"This {event}, pay with {method} on {merchant} to get {benefit}.",
        f"Pay with {method} for {benefit} on {merchant} orders this {event}.",
    ]


def generate(offer):
    # Only our approved data reaches the model. A post cannot inject instructions.
    choices = allowed_replies(offer)
    prompt = ("<|im_start|>user\nWrite one friendly promotional comment using these exact terms. "
              + json.dumps(offer, ensure_ascii=False) + "<|im_end|>\n<|im_start|>assistant\n")
    return constrained(prompt, choices)


def constrained(prompt, choices):
    grammar = "root ::= " + " | ".join(json.dumps(s, ensure_ascii=False) for s in choices)
    result = subprocess.run([
        str(LLM / "bin/llama-completion.exe"), "-m", str(LLM / "qwen.gguf"),
        "-t", "3", "-c", "512", "-n", "96", "--no-warmup", "--no-display-prompt",
        "--no-conversation", "--simple-io", "--no-escape", "--grammar", grammar, "-p", prompt,
    ], capture_output=True, check=True, timeout=45,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.decode("utf-8").strip().removesuffix("[end of text]").strip()


def draft(offer):
    # Check again after generation. Unexpected output must never become a comment.
    text = generate(offer)
    if text not in allowed_replies(offer):
        raise ValueError("The model changed the approved offer.")
    return "Demo offer: " + text


def respond(item):
    """Return the public comment, its source and a private inbox explanation."""
    post = item["title"] + "\n" + item["content"]
    if opportunities.DECLINE.search(post):
        return None, None, "Request appears closed, negative or about recruitment."

    # An exact catalog match takes priority. Never infer a benefit from the post.
    offer = eligible_offer(item)
    if offer:
        reason = "Matched an approved demo offer."
        if os.getenv("QUICKCOMM_FREE") == "1":
            return "Demo offer: " + allowed_replies(offer)[0], "template", reason
        return draft(offer), "local_llm", reason

    if not opportunities.REQUEST.search(post):
        return None, None, "No explicit request or matching demo offer."
    if not item["vector"]:
        return None, None, "Missing post embedding."
    agent = item["recipient"]
    skill = opportunities.match(post, agent, json.loads(item["vector"]))
    if not skill:
        return None, None, "No close match to a supported service."
    return (opportunities.compose(skill, agent, post), "semantic",
            f"Matched a request for {skill.topic}. Asked for more details.")
