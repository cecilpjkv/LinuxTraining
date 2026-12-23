"""Escalations: the technician opens a chat with the owner (or, once the owner said so, with management) about a client's
request they must not decide themselves. The owner complains when it is the wrong thing to escalate, the wrong kind, or when
information is missing. The decision then has to be told to the client."""
import re

from ...models import WorkItem
from . import owner

CATEGORIES = {"billing": "Billing", "sales": "Sales", "decision": "Decision", "management": "Management"}
MANAGEMENT = "Management"
CHECKS = [("case", "Was something to escalate", 40), ("category", "Right kind of escalation", 20), ("info", "Complete information", 40)]

WRONG = "Why do you send me this? {no} is your job, there is nothing in it that I have to decide. Read the ticket again and solve it yourself."
ALREADY = "I already decided this one. Read what I wrote and tell the client."
NOT_VIA_OWNER = "We only look at cases that Raymond has passed on to us. Please talk to him first."
WRONG_KIND = "First of all, this is {right}, not {given}. Please look properly before you escalate."
MISSING = "How am I supposed to decide this? You did not tell me {what}. Give me all the information."
GIVE_UP = "I have no time for guessing. Come back when you have everything together."
TO_MANAGEMENT = "Thanks, now I have the full picture. This one is above what I want to decide alone: escalate it to management, with the same details."
RIGHT_CALL = "Good that you told me. {criteria} Go on like that and keep me posted."
RECEIVED = "Thank you, we have received your escalation. You will get a decision in a moment."
TELL_CLIENT = "{decision} Please tell the client."

HOLD = re.compile(r"\b(escalat\w*|check (?:this |that |it )?with|clarify|forward\w*|pass(?:ed|ing)? (?:this|it|that)|ask(?:ed|ing)? (?:my|our|the)|manage(?:r|ment)|(?:billing|sales) (?:team|department)|get back to you)\b", re.I)
COMMIT = re.compile(r"\b(refund\w*|credit\w*|discount|approved?|free of charge|for free|compensat\w*|we (?:can|will) (?:offer|give|pay|grant)|you (?:will )?(?:get|receive)|no problem|of course)\b", re.I)


def request_of(item: WorkItem) -> dict | None:
    return next((a for a in item.state.get("asks", []) if a["kind"] == "business"), None)


def missing(ask: dict, text: str) -> list[str]:
    return [label for label, rx in ask["needs"] if not re.search(rx, text, re.I)]


def judge(category: str, about: WorkItem, said: str, first: bool, tries: int) -> dict:
    """What the owner or management answers: {text, close, points (check -> 0..1), decide, to_management}."""
    ask = request_of(about)
    if category == "management":
        if not ask or not ask.get("to_management"):
            return {"text": NOT_VIA_OWNER, "close": "ended", "points": {}}
    elif not ask:
        if about.kind == "chat" and about.content.get("escalation_required") and category == "decision":
            return {"text": RIGHT_CALL.format(criteria=about.content.get("escalation_criteria", "")), "close": "resolved", "points": {"case": 1, "category": 1, "info": 1}}
        return {"text": WRONG.format(no=owner.number(about)), "close": "ended", "points": {}}
    if ask.get("decided"):
        return {"text": ALREADY, "close": "ended", "points": {"case": 0.5}}
    right = category == "management" or category == ask["category"]
    points = {"case": 1, "category": float(right), "info": max(0.0, 1 - 0.5 * tries)}
    scold = "" if right or not first else WRONG_KIND.format(right=f"a {ask['category']} matter", given=category) + " "
    lacking = missing(ask, said)
    if lacking:
        if tries >= 2:
            return {"text": GIVE_UP, "close": "ended", "points": {**points, "info": 0}}
        return {"text": scold + MISSING.format(what=" or ".join([", ".join(lacking[:-1]), lacking[-1]] if len(lacking) > 1 else lacking)), "close": None, "points": {**points, "info": 0}}
    if category == "management":
        return {"text": RECEIVED, "close": None, "points": points, "later": True}
    if ask["management"]:
        return {"text": scold + TO_MANAGEMENT, "close": "resolved", "points": points, "to_management": True}
    return {"text": scold + TELL_CLIENT.format(decision=ask["decision"]), "close": "resolved", "points": points, "decide": True}
