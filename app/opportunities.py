"""Match explicit requests to services the simulated agents can discuss."""

from dataclasses import dataclass
from functools import cache
import re

from app.embeddings import embed


@dataclass(frozen=True)
class Skill:
    topic: str
    keywords: str
    example: str
    question: str
    follow_up: str
    exclude: str = ""


# Each example describes the buyer's goal. The questions are reviewed text:
# the agent can ask for details but cannot quote a price or promise supply.
SCOOTERS = Skill(
    "electric scooters", r"electric (?:delivery )?(?:scooters?|two[- ]wheelers?)|e[- ]?scooters?|ev scooters?",
    "We need electric scooters for our delivery fleet.",
    "How many scooters would you need for the first rollout?",
    "Which cities would the fleet operate in?",
    r"mechanics?|repairs?|maintenance|insurance|financing|loans?|chargers?|charging|spare parts",
)
PAYMENTS = Skill(
    "digital payments", r"payments?|upi|cashback partners?|qr codes?|checkout",
    "We are looking for a payment partner for UPI checkout and cashback on orders.",
    "Which checkout channels should the partnership cover?",
    "What monthly transaction volume do you expect?",
)
RESTAURANTS = Skill(
    "restaurant partnerships", r"restaurant partnerships?|food delivery partners?|meal delivery partners?|our restaurant",
    "Our restaurant is seeking a food delivery partner for online orders.",
    "Which neighbourhoods should the delivery service cover?",
    "How many restaurant locations would participate?",
)

# Use the same names as agents.json. A company's interests alone do not
# authorize it to act as a provider (e.g. a scooter maker seeking a loan).
SKILLS = {
    "Ather Energy": [
        SCOOTERS,
        Skill("EV charging", r"chargers?|charging", "We need EV charging stations for electric vehicles.",
              "Where would you need charging points?", "How many vehicles would charge at once?"),
    ],
    "Bajaj Auto": [
        SCOOTERS,
        Skill("motorcycles", r"motorcycles?|motorbikes?", "We need motorcycles for our fleet.",
              "What daily distance should each motorcycle cover?", "Which routes are you planning?"),
    ],
    "PhonePe": [PAYMENTS],
    "Paytm": [PAYMENTS],
    "Swiggy": [RESTAURANTS],
    "Zomato": [RESTAURANTS],
    "HDFC Bank": [
        Skill("vehicle financing", r"vehicle loans?|vehicle financing|auto loans?|loans? to buy|emi", "We need a vehicle loan or financing partner.",
              "Which vehicle types need financing?", "Would the applicants be individuals or businesses?"),
        Skill("card partnerships", r"cards?", "Looking for a credit card partner for card offers.",
              "Which purchases would the card campaign cover?", "When would the campaign run?"),
    ],
    "Flipkart": [
        Skill("online retail", r"marketplace|online retail|e-commerce|sell online",
              "We need an online retail marketplace to sell our products.",
              "What product categories would you like to list?", "Where would orders ship from?"),
    ],
    "MakeMyTrip": [
        Skill("travel bookings", r"hotels?|flights?|travel", "Looking for a hotel and flight booking partner.",
              "Which destinations are you considering?", "How many people will be travelling?"),
    ],
    "Airtel": [
        Skill("broadband", r"broadband|internet|wi-?fi", "We need a broadband provider for our offices.",
              "Which locations need connectivity?", "What bandwidth does each site require?"),
        Skill("mobile data", r"mobile data|sim cards?", "We need mobile data plans for our employees.",
              "How many mobile connections do you need?", "What data usage do you expect per connection?"),
    ],
}

# Short queries let the existing cross-encoder check the provider's actual profile.
PROBES = {
    "PhonePe": "UPI payments", "Paytm": "Merchant payments",
    "vehicle financing": "Who offers vehicle loans?", "card partnerships": "Credit card offers",
    "travel bookings": "Hotels and flights", "broadband": "Broadband services",
}


REQUEST = re.compile(r"\b(looking for|seek(?:ing)?|need(?:ed)?|in search of|interested in|"
                     r"requesting|want(?:ed)?|inviting|can (?:you|anyone|someone|a)|who can|"
                     r"partners? (?:required|wanted)|require)\b", re.I)
DECLINE = re.compile(r"\b(no|not|never|without|don['’]t|do not|already found|closed|"
                     r"cancelled|canceled|withdrawn|expired|hiring|vacanc(?:y|ies)|jobs?)\b", re.I)


@cache
def example_vectors(skill):
    # Only the finite, public examples are cached. The post vector is reused.
    # A writing assignment can share almost all its nouns with a real order.
    informational = f"Please write an article about the history of {skill.topic}."
    return embed(skill.example), embed(informational)


def match(text, agent, vector):
    """Return the closest supported request, or abstain on weak evidence."""
    if not REQUEST.search(text) or DECLINE.search(text):
        return None
    best, best_score = None, 0.50
    for skill in SKILLS.get(agent, []):
        if not re.search(r"\b(?:" + skill.keywords + r")\b", text, re.I):
            continue
        # A request to repair or finance scooters is not a request to supply them.
        if skill.exclude and re.search(r"\b(?:" + skill.exclude + r")\b", text, re.I):
            continue
        # Both MiniLM vectors have unit length, so their dot product is cosine similarity.
        request, informational = example_vectors(skill)
        score = sum(a * b for a, b in zip(vector, request, strict=True))
        unrelated = sum(a * b for a, b in zip(vector, informational, strict=True))
        if score >= best_score and score > unrelated:
            best, best_score = skill, score
    return best


def approved_question(skill, agent, text):
    # If a quantity was supplied, ask about a different requirement.
    quantity = re.search(
        r"\b\d[\d,]*\s+(?:electric |delivery )*(?:scooters?|vehicles?|riders?|connections?)\b", text, re.I
    )
    second = agent in {"Bajaj Auto", "Paytm", "Zomato"}
    question = skill.follow_up if second or quantity else skill.question
    if skill is SCOOTERS and second and quantity:
        question = "What daily range would each rider need?"
    return question


def compose(skill, agent, text):
    question = approved_question(skill, agent, text)
    return f"We’re interested in discussing {skill.topic}. {question}"
