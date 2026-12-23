"""The back and forth of a ticket. After an answer the client writes again: with doubts about it, another problem, or one
long message holding several questions. Every question is stored as an "ask" in item.state and checked against the
technician's next replies, with the same matching rules that score the solution."""
import random
import re
from functools import lru_cache

from ...content import followups as F
from ...content.library import INFO
from ..written import ai_signs, lexicon_terms, quotes, too_technical
from ..written.matching import match

CAUSE = re.compile(r"\b(because|cause[ds]?|due to|reason|after|since|was (?:stopped|disabled|missing|wrong|changed|full|removed|blocked|not))\b", re.I)
PREVENT = re.compile(r"\b(prevent|again|reboot|restart|automatic(?:ally)?|enabled?|monitor\w*|alert\w*|permanent(?:ly)?|from now on|future|will (?:not|stay|start|keep)|won't)\b", re.I)
EXPLAIN = re.compile(r"\b(is|are|means?|works?|basically|simply|in other words|you (?:do not|don't) (?:need|have) to)\b", re.I)

MIX = {"easy": ["doubt", "doubt", "new", "doubt", "doubt"], "mixed": ["doubt", "new", "long", "doubt", "doubt"], "hard": ["long", "doubt", "new", "doubt", "long"]}


def plan(rng: random.Random, n: int, level: str) -> list[str]:
    """The kinds of the follow-ups a client will send, in order."""
    kinds = MIX[level][:n]
    rng.shuffle(kinds)
    return kinds


def _points(case: dict) -> list[dict]:
    return [p for p in case["resolution_points"] if p["match_method"] != "manual"]


def _doubt(item, said: str, rng: random.Random) -> dict:
    asked = {a["key"] for a in item.state.get("asks", [])}
    options = []
    if item.kind == "steps":  # something the technician has not said yet comes first
        open_points = [(n, p) for n, p in enumerate(_points(item.content)) if f"point{n}" not in asked and not match(p["match_method"], p["match_value"], said).passed]
        if open_points:
            n, p = open_points[0]
            return {"key": f"point{n}", "kind": "point", "rules": [[p["match_method"], p["match_value"]]], "expected": [p["description"]],
                    "q": rng.choice(F.POINT["next_step" if p["category"] == "next_step" else "technical"])}
    else:
        options = [(k, q) for k, q in F.SERVER if k not in asked]
    if options:
        kind, q = rng.choice(options)
        return {"key": kind, "kind": kind, "q": q, "expected": ["What caused it" if kind == "cause" else "What keeps it from coming back"]}
    terms = [t for t in lexicon_terms(said) if f"term:{t}" not in asked]
    if terms:
        t = rng.choice(terms)
        return {"key": f"term:{t}", "kind": "term", "term": t, "q": rng.choice(F.TERM).format(term=t), "expected": [f"What {t} means"]}
    kind, q = rng.choice(F.SERVER)
    return {"key": kind, "kind": kind, "q": q, "expected": ["What caused it" if kind == "cause" else "What keeps it from coming back"]}


def _new(item, rng: random.Random) -> dict | None:
    extra = item.content.get("extra_case")
    if not extra or any(a["kind"] == "new" for a in item.state.get("asks", [])):
        return None
    return {"key": "new", "kind": "new", "rules": [[p["match_method"], p["match_value"]] for p in _points(extra)],
            "expected": [p["description"] for p in _points(extra)], "title": extra["title"], "q": extra["customer_message"]}


def compose(item, kind: str, said: str, rng: random.Random) -> tuple[str, list[dict]]:
    """The client's next message and the questions in it."""
    if kind == "business":
        b = item.content["business"]
        return b["q"], [{"key": "business", "kind": "business", "rules": [["any_of", b["tell"]]], "expected": [b["decision"]],
                         **{k: b[k] for k in ("q", "category", "needs", "management", "decision")}}]
    new = _new(item, rng) if kind in ("new", "long") else None
    if kind == "new" and new:
        return rng.choice(F.NEW_ISSUE).format(msg=new["q"]), [new]
    first = _doubt(item, said, rng)
    if kind != "long":
        return first["q"], [first]
    asks = [first] + ([new] if new else [])
    if not new:
        item.state = {**item.state, "asks": item.state.get("asks", []) + [first]}  # so that the second doubt differs
        second = _doubt(item, said, rng)
        item.state = {**item.state, "asks": item.state["asks"][:-1]}
        if second["key"] != first["key"]:
            asks.append(second)
    body = [rng.choice(F.LONG_START), rng.choice(F.LONG_MIDDLE) + " " + first["q"]]
    for a in asks[1:]:
        body.append(rng.choice(F.NEW_ISSUE).format(msg=a["q"]) if a["kind"] == "new" else a["q"])
    return "\n\n".join(body + [rng.choice(F.LONG_END)]), asks


REQUEST = re.compile(r"\?|\b(please|could you|can you|would you|send|tell|let (?:me|us) know|need|provide|share|show|copy|check|confirm|what|when|which|who|where)\b", re.I)


@lru_cache
def _topic(key: str) -> re.Pattern:
    return re.compile(rf"\b(?:{INFO[key][1]})\b", re.I)


def requested(info: list[dict], text: str) -> list[str]:
    """The topics of a ticket's hidden information that a message asks for."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if REQUEST.search(s)]
    return [i["key"] for i in info if any(_topic(i["key"]).search(s) for s in sentences)]


def missing(item) -> list[dict]:
    """What the ticket cannot be solved without and the technician has not asked for."""
    asked = item.state.get("info_asked", [])
    return [i for i in item.content.get("info", []) if i["needed"] and i["key"] not in asked]


def client_level(item) -> str | None:
    """How much technical language this client can follow; None: no limit."""
    c = item.content
    if item.kind == "chat":
        persona = c.get("persona", "").lower()
        return "non_technical" if "non-technical" in persona or "confused" in persona else None
    return c.get("technical_level") or ("basic_technical" if c.get("character") == "simple" else None)


def style_faults(item, text: str) -> dict[str, list[str]]:
    """robotic: sounds like a chatbot; technical: too technical for this client. Each with what gave it away."""
    known = "\n".join([m.body for m in item.messages if m.sender == "customer"] + [p["description"] for p in item.content.get("resolution_points", [])]
                      + [p["description"] for p in (item.content.get("extra_case") or {}).get("resolution_points", [])]
                      + [item.content.get(k) or "" for k in ("root_cause", "correct_technical_resolution")])
    found = {"robotic": ai_signs(text), "technical": too_technical(text, client_level(item), known)}
    return {k: v for k, v in found.items() if v}


def grade(ask: dict, text: str) -> float:
    """0..1: how far a reply answers the question."""
    words = len(text.split())
    if ask["kind"] in ("point", "new"):
        return sum(match(m, v, text).passed is True or quotes(e, text) for (m, v), e in zip(ask["rules"], ask["expected"])) / len(ask["rules"])
    if ask["kind"] == "business":
        return sum(match(m, v, text).passed is True for m, v in ask["rules"]) / len(ask["rules"])
    if words < 8:
        return 0.0
    if ask["kind"] == "term":
        return 1.0 if ask["term"].lower() in text.lower() or (words >= 12 and EXPLAIN.search(text)) else 0.0
    return 1.0 if (CAUSE if ask["kind"] == "cause" else PREVENT).search(text) else 0.0


def is_open(ask: dict) -> bool:
    return not ask.get("done")


def _undecided(ask: dict, text: str, holding: bool) -> dict:
    """A reply to a billing, sales or decision request before the owner has decided it."""
    from . import escalation as E
    if holding or E.HOLD.search(text):
        return ask  # "I will check this with billing": the client waits
    if E.COMMIT.search(text):
        return {**ask, "done": True, "score": 0, "unapproved": True}  # promised or refused without asking anybody
    if ask.get("repeated"):
        return {**ask, "done": True}
    return {**ask, "repeated": True, "ask_again": True}


def answer(asks: list[dict], text: str, holding: bool, faults: dict | None = None, proven: bool = False) -> tuple[list[dict], list[dict]]:
    """The asks after a reply, and those the client has to repeat. `holding`: the technician only asked for time."""
    out, again = [], []
    for a in asks:
        if is_open(a) and a["kind"] == "business" and not a.get("decided"):
            a = _undecided(a, text, holding)
            if a.pop("ask_again", False):
                again.append(a)
        elif is_open(a) and a["kind"] == "style":
            if not holding:  # only the new reply counts: it has to be better
                a = {**a, "done": True, "score": 0 if a["style"] in (faults or {}) else 1}
        elif is_open(a) and a["kind"] == "proof":
            if proven or not holding:
                a = {**a, "done": True, "score": int(proven)}
        elif is_open(a):
            a = {**a, "heard": f"{a.get('heard', '')} {text}".strip()}
            a["score"] = max(a.get("score", 0), grade(a, a["heard"]))
            if a["score"] >= 0.5:
                a["done"] = True
                a["score"] = round(a["score"] * (0.7 if a.get("repeated") else 1), 2)
            elif not holding:
                if a.get("repeated"):
                    a["done"] = True  # the client gives up on it
                else:
                    a["repeated"] = True
                    again.append(a)
        out.append(a)
    return out, again

