"""Small, editable partnership rules. No company names or API calls needed."""

import re

# Require both a topic and an action. A delivery delay isn't a promotion.
# A recipient must also belong to a partner industry AND mention a relevant
# capability in its profile. This avoids boosting every bank for every sale.
RULES = [
    {
        "topic": r"\b(deliver(?:y|ies)|restaurants?|meals?|shopping|retail|orders?|hotels?|flights?|e-commerce)\b",
        "action": r"\b(discounts?|offers?|cashback|sale|deals?|coupons?)\b|\d+\s*%\s*off\b",
        "industries": ["fintech", "banking", "payments", "payments & fintech"],
        "keywords": ["cashback", "upi", "payments", "cards", "merchant"],
        "partner_queries": ["Digital payments and cashback", "Merchant discounts, card offers or payment rewards"],
        "reason": "A merchant offer can pair with payments, card rewards or cashback.",
    },
    {
        "topic": r"\b(vehicles?|scooters?|motorcycles?|cars?|evs?)\b",
        "action": r"\b(launch(?:es|ed|ing)?|bookings?|preorders?|sale)\b",
        "industries": ["banking", "fintech", "lending"],
        "keywords": ["loans", "financing", "credit"],
        "partner_queries": ["Who offers vehicle loans?"],
        "reason": "A vehicle launch can create demand for financing.",
    },
    {
        "topic": r"\b(vehicles?|scooters?|motorcycles?|cars?|evs?)\b",
        "action": r"\b(financing|loans?|emi)\b",
        "industries": ["automotive", "automobile"],
        "keywords": ["financing", "loans", "emi"],
        "partner_queries": ["Vehicle financing"],
        "reason": "A vehicle financing offer matches a manufacturer's financing interests.",
    },
]


def matching_rules(text):
    # Only trusted rule data goes into the database's partner lookup.
    text = text.lower()
    return [
        rule for rule in RULES
        if re.search(rule["topic"], text) and re.search(rule["action"], text)
    ]
