"""Deterministic scoring. Each category (weight W) gets a fraction from the case items mapped to it and/or its metric
(language, customer handling, response time); both present: the average. A category with neither is left out and the
total is rescaled. Prohibited wording is then deducted."""
from . import constants as C
from . import language, matching, tone
from .language import lexicon  # noqa: F401  (loads language.lexicon)

# key, name, weight, metric ("items" = only the case's items)
CATEGORIES = [
    ("technical", "Technical resolution", 30, "items"),
    ("information", "Required information", 20, "items"),
    ("grammar", "Grammar & English", 10, "grammar"),
    ("professionalism", "Professionalism", 10, "professionalism"),
    ("empathy", "Empathy", 10, "empathy"),
    ("tone", "Tone", 5, "tone"),
    ("clarity", "Clarity", 5, "clarity"),
    ("customer_handling", "Customer handling", 5, "customer_handling"),
    ("response_time", "Response time", 5, "response_time"),
]
KEYS = {c[0] for c in CATEGORIES}

GLOBAL_PROHIBITED = [
    ("Tells the customer to calm down", 5, "any_of", "calm down|relax|chill out"),
    ("Says the problem is not our responsibility", 5, "regex", r"\bnot (our|my) (problem|fault|responsibility|job)\b"),
    ("Blames the customer", 5, "regex", r"\b(your fault|you (broke|caused|messed up)|because of you)\b"),
    ("Condescending wording", 3, "any_of", "obviously|as i already said|as i already told you|as i already mentioned|as i said before|as already mentioned|you should have known"),
    ("Dismissive wording", 5, "any_of", "nothing we can do|deal with it|not my job|whatever|you need to wait"),
    ("Informal slang", 2, "regex", r"\b(gonna|wanna|lol|dude|plz|pls|thx|u r)\b"),
]


def _key(category: str, default: str) -> str:
    if category in KEYS:
        return category
    mapped = C.CATEGORY_TO_SCORING_KEY.get(category)
    return mapped if mapped in KEYS else default


def response_time_fraction(elapsed: float, limit: float) -> float:
    """Full marks up to half the time limit, falling linearly to 0.5 at the limit; 0 after it."""
    if limit <= 0 or elapsed > limit:
        return 0.0
    half = limit / 2
    return 1.0 if elapsed <= half else 1 - 0.5 * (elapsed - half) / half


def conduct(text: str) -> list[dict]:
    """Wording no client should ever read, in any message: [{description, deduction, evidence}]."""
    out = []
    for desc, points, method, value in GLOBAL_PROHIBITED:
        m = matching.match(method, value, text)
        if m.passed is True:
            out.append({"description": desc, "deduction": points, "evidence": m.evidence})
    return out


def quotes(finding: str, text: str) -> bool:
    """The reply repeats a finding nearly word for word. The word rules of a few cases miss exactly that."""
    words = lambda t: {w.strip(".,;:!?()\"'") for w in t.lower().split()} - {""}
    wanted = {w for w in words(finding) if len(w) > 3 or any(c.isdigit() for c in w)}
    return len(wanted) >= 3 and len(wanted & words(text)) >= 0.85 * len(wanted)


def context(case: dict) -> dict:
    return {"technical_level": case.get("technical_level", "basic_technical"), "personalities": case.get("personality", [])}


def language_quality(text: str, case: dict) -> float:
    """0..1: how well a reply is written, without a case to compare it to."""
    m = language.get_evaluator().evaluate(text, context(case)).metrics()
    return sum(m.values()) / len(m)


def wording(text: str, case: dict) -> float:
    """0..1: only how correct, professional and clear the language is."""
    m = language.get_evaluator().evaluate(text, context(case)).metrics()
    return (2 * m["grammar"] + m["professionalism"] + m["clarity"]) / 4


def lexicon_terms(text: str) -> list[str]:
    """The technical words in a text that a client may not know."""
    return language.lexicon.jargon_terms(text)


def evaluate(text: str, case: dict, elapsed: float, limit: float, said: str | None = None) -> dict:
    """A steps ticket: {total, categories, items, violations, issues}. The solution `text` is judged for its language; what
    the client had to be told counts wherever it was said in the conversation (`said`, all replies together)."""
    said = said or text
    ctx = context(case)
    lang = language.get_evaluator().evaluate(text, ctx)
    metrics = lang.metrics()
    handling, _checks = tone.evaluate(text, ctx)
    if handling is not None:
        metrics["customer_handling"] = handling
    metrics["response_time"] = response_time_fraction(elapsed, limit)
    check = tone.checker(said, ctx)

    items = []
    for group, default in (("resolution_points", "technical"), ("requirements", "information"), ("communication", "customer_handling")):
        for it in case.get(group, []):
            m = matching.match(it["match_method"], it["match_value"], said, check)
            passed = True if group == "resolution_points" and quotes(it["description"], said) else m.passed
            key = "information" if group == "requirements" else _key(it.get("category", ""), default)
            items.append({"category": key, "description": it["description"], "passed": passed,
                          "points": it["points"] if passed else 0, "max": it["points"]})
    categories, got, weight = [], 0.0, 0
    for key, name, w, source in CATEGORIES:
        mine = [i for i in items if i["category"] == key and i["passed"] is not None]
        possible = sum(i["max"] for i in mine)
        parts = [sum(i["points"] for i in mine) / possible] if possible else []
        if source != "items" and metrics.get(source) is not None:
            parts.append(metrics[source])
        if not parts:
            continue
        frac = sum(parts) / len(parts)
        got, weight = got + w * frac, weight + w
        categories.append({"key": key, "label": name, "points": round(w * frac, 1), "max": w})
    violations = conduct(said)
    for it in case.get("prohibited", []):
        m = matching.match(it["match_method"], it["match_value"], said, check)
        if m.passed is True:
            violations.append({"description": it["description"], "deduction": it["deduction"], "evidence": m.evidence})
    total = max(0.0, (100 * got / weight if weight else 0) - sum(v["deduction"] for v in violations))
    return {"total": round(total, 1), "categories": categories, "items": items, "violations": violations, "issues": lang.issues[:20]}
