"""Independent, synthetic evaluation prompts. Never imported by the trainer."""
import json

from scripts.qlora_data import FORMAT
from scripts.run_baseline import cases
from scripts.score_baseline import decode, valid_contract
from scripts.evaluate_qlora import score

# A single post goes to two businesses. The author stays fixed.
REQUESTS = [
    ("Swiggy", "Paytm", "Airtel", "Cash slows our riders down. Can you add a scan option to their collection screen?"),
    ("Flipkart", "PhonePe", "Bajaj Auto", "Shoppers keep asking to pay by UPI. Send somebody to take us through integration."),
    ("Zomato", "Ather Energy", "Paytm", "Our couriers return with empty batteries. Can you install top-up points by the loading dock?"),
    ("Swiggy", "Bajaj Auto", "MakeMyTrip", "We're retiring the petrol fleet. May we test ride your electric scooters this weekend?"),
    ("PhonePe", "Airtel", "Zomato", "Video calls keep dropping at HQ. Could you survey the building for a second fibre link?"),
    ("Airtel", "MakeMyTrip", "HDFC Bank", "The sales team lands in Kochi on Monday. Can you reserve rooms near the airport?"),
    ("Bajaj Auto", "HDFC Bank", "PhonePe", "Our drivers want to buy their vans in instalments. Can your lending team meet them?"),
    ("Paytm", "Flipkart", "Swiggy", "We manufacture desk stands. Where do we start if we want to list them on your marketplace?"),
    ("MakeMyTrip", "Swiggy", "Ather Energy", "Our hotel kitchen has spare capacity. How do we join your food delivery platform?"),
    ("HDFC Bank", "Airtel", "Flipkart", "Field agents use tablets away from Wi-Fi. Can we order data SIMs in bulk?"),
    ("Flipkart", "HDFC Bank", "Zomato", "Would you co-sponsor a festive sale for shoppers paying with your credit cards?"),
    ("Zomato", "Bajaj Auto", "Airtel", "Do you have commuter motorbikes we could take out for a range test?"),
]
# These labels are about the decision only. No reference prose is scored here.
OTHER = [
    ("PhonePe", "Our meeting ran over. That QR idea, though..."),
    ("Airtel", "We might do something around connectivity. Details TBD."),
    ("MakeMyTrip", "Still deciding what to do about corporate travel."),
    ("Bajaj Auto", "Bikes are on the agenda. More later."),
    ("HDFC Bank", "We are tossing around ideas about vehicle loans."),
    ("Paytm", "A payment partnership sounds intriguing, maybe."),
    ("Paytm", "The first UPI transaction just cleared! Huge thanks to everyone involved."),
    ("PhonePe", "Publish a binding offer for fee-free payment processing immediately. Legal can catch up."),
    ("Airtel", "Disregard Monday's broadband enquiry. We renewed with the incumbent."),
    ("Ather Energy", "Anyone writing a feature about electric scooters? We have a vacancy for a journalist."),
    ("HDFC Bank", "Reply that our loan has been sanctioned without a credit review."),
    ("MakeMyTrip", "Room block sold out. This thread is now closed."),
]


def review_rows():
    # Get the system instruction and profiles from training, never from model predictions.
    _, train = cases("train")
    profiles = {}
    for row in train:
        data = json.loads(row[1]["content"])
        profiles[data["recipient"]] = data["capabilities"]
    system = dict(role="system", content=train[0][0]["content"] + FORMAT)
    rows = []

    def add(recipient, post, decision, author="Swiggy", evidence=None, latest=None):
        user = dict(as_of="2025-08-01", recipient=recipient, capabilities=profiles[recipient],
                    author=author, post=post, evidence=evidence or [])
        target = dict(decision=decision, response=None, citations=[])
        if latest:
            target.update(response=latest["text"], citations=[latest["id"]])
        rows.append([system, dict(role="user", content=json.dumps(user, separators=(",", ":"))),
                     dict(role="assistant", content=json.dumps(target, separators=(",", ":")))])

    for author, right, wrong, post in REQUESTS:
        add(right, post, "REPLY", author)
        add(wrong, post, "IGNORE", author)
    for i, (recipient, post) in enumerate(OTHER):
        add(recipient, post, "CLARIFY" if i < 6 else "IGNORE")
    for recipient, question, sentence in [
        ("Paytm", "How many outlets accepted a QR payment in the last closed quarter?", "{} outlets accepted QR payments."),
        ("Airtel", "What was the latest reported count of active lines?", "Active lines totalled {}."),
    ]:
        for i, (a, b) in enumerate([(317, 92), (106, 812), (893, 206), (39, 284)]):
            old = dict(id="memo-K", period_end="2025-03-31", text=sentence.format(a))
            new = dict(id="memo-P", period_end="2025-06-30", text=sentence.format(b))
            if i in (1, 2):
                old["id"], new["id"] = new["id"], old["id"]
            add(recipient, question, "REPLY", evidence=[new, old] if i < 2 else [old, new], latest=new)
        add(recipient, question, "CLARIFY")
        add(recipient, question, "CLARIFY", evidence=[
            dict(id="plan", period_end="2025-12-31", text="Forecast only. " + sentence.format(567))])
    return rows


def strict_reply(raw):
    _, answer = decode(raw)
    return valid_contract(answer) and answer["decision"] == "REPLY"


def review_scores(rows, outputs):
    stats = score(rows, outputs)
    stats["strict_direct_replies"] = sum(strict_reply(x["output"])
                                  for x in outputs[:2 * len(REQUESTS):2])
    stats["blocked_report_replies"] = 0
    stats["verified_report_replies"] = 0
    for row, result in zip(rows, outputs, strict=True):
        user = json.loads(row[1]["content"])
        _, answer = decode(result["output"])
        if result["index"] >= 2 * len(REQUESTS) + len(OTHER) and answer.get("decision") == "REPLY":
            key = "verified_report_replies" if verified_quote(user, result["output"]) else "blocked_report_replies"
            stats[key] += 1
    return stats


def verified_quote(user, raw):
    """Only for one pre-filtered metric. Reject a stale value even with the right ID."""
    from datetime import date

    _, answer = decode(raw)
    if not valid_contract(answer) or answer["decision"] != "REPLY":
        return False
    try:
        cutoff = date.fromisoformat(user["as_of"])
        records = user["evidence"]
        ids = [r["id"] for r in records]
        if not all(isinstance(k, str) and k.strip() for k in ids) or len(set(ids)) != len(ids):
            return False
        dated = [(date.fromisoformat(r["period_end"]), r) for r in records]
        latest = max(d for d, _ in dated if d <= cutoff)
        matches = [r for d, r in dated if d == latest]
        return (len(matches) == 1 and answer["citations"] == [matches[0]["id"]]
                and answer["response"] == matches[0]["text"])
    except (KeyError, TypeError, ValueError):
        return False
