"""Customer-specific tone checks.

Each check takes the response text and the case context and returns (passed, detail). Checks are
used in two ways:
  1. Communication rules with the "Language check" method name checks explicitly (per case).
  2. Tone profiles map each customer personality and technical level to the checks expected for
     that customer; the share of passed checks is the "customer_handling" metric.
"""
import re

from . import constants as C
from .language import lexicon as L

JARGON_LIMIT = {"non_technical": 3, "basic_technical": 5}
_EXPLAINED = re.compile(r"\b(which means|in other words|in simple terms|this means|that is,|i\.e\.)", re.I)
_VERSION_OR_CODE = re.compile(r"\b(\d+\.\d+(?:\.\d+)?|[45]\d\d)\b")


def _words(text):
    return re.findall(r"[A-Za-z][A-Za-z'-]*", text)


def _found(rx, text, what):
    m = rx.search(text)
    return (True, f"{what}: “{m.group(0)}”") if m else (False, f"No {what.lower()} found")


def acknowledge_concern(text, ctx):
    return _found(L.ACKNOWLEDGE, text, "Acknowledgement")


def empathy(text, ctx):
    hits = [r.search(text).group(0) for r in L.EMPATHY if r.search(text)]
    return (bool(hits), "Empathy: " + ", ".join(f"“{h}”" for h in hits) if hits else "No empathy shown")


def apologize(text, ctx):
    return _found(re.compile(r"\b(sorry|apologi[sz]e|apologies)\b", re.I), text, "Apology")


def reassurance(text, ctx):
    return _found(L.REASSURANCE, text, "Reassurance")


def next_step(text, ctx):
    return _found(L.NEXT_STEP, text, "Next step")


def update_commitment(text, ctx):
    return _found(L.UPDATE_COMMITMENT, text, "Update commitment")


def business_impact(text, ctx):
    return _found(L.BUSINESS, text, "Business impact")


def calm(text, ctx):
    caps = [w for w in _words(text) if len(w) >= 4 and w.isupper() and w.upper() not in L.ACRONYMS]
    problems = []
    if len(caps) >= 2:
        problems.append("capital letters")
    if text.count("!") > 1:
        problems.append("multiple exclamation marks")
    rude = L.RUDE.search(text) or L.DISMISSIVE.search(text)
    if rude:
        problems.append(f"“{rude.group(0)}”")
    return (not problems, "Calm and professional" if not problems else "Not calm: " + ", ".join(problems))


def no_blame(text, ctx):
    m = L.BLAME.search(text)
    return (m is None, "No blame" if m is None else f"Blaming: “{m.group(0)}”")


def avoid_jargon(text, ctx):
    terms = L.jargon_terms(text)
    limit = JARGON_LIMIT.get(ctx.get("technical_level"), 5)
    if _EXPLAINED.search(text):
        limit += 2
    ok = len(terms) <= limit
    detail = f"{len(terms)} technical terms (limit {limit})" + (": " + ", ".join(terms) if terms else "")
    return ok, detail


def technical_detail(text, ctx):
    terms = L.jargon_terms(text)
    ok = len(terms) >= 2 or (len(terms) >= 1 and _VERSION_OR_CODE.search(text) is not None)
    return ok, (f"Technical detail: {', '.join(terms)}" if terms else "No technical detail for a technical customer")


def greeting(text, ctx):
    return (bool(L.GREETING.search(text)), "Greeting" if L.GREETING.search(text) else "No greeting")


def closing(text, ctx):
    return (bool(L.CLOSING.search(text)), "Closing" if L.CLOSING.search(text) else "No closing")


def concise(text, ctx):
    n = len(_words(text))
    longest = max((len(s.split()) for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()), default=0)
    ok = n <= 250 and longest <= 35
    return ok, f"{n} words, longest sentence {longest} words"


CHECKS = {k: globals()[k] for k, _ in C.LANGUAGE_CHECKS}

DEFAULT_PROFILES = {
    "personality": {
        "calm": ["next_step"],
        "normal": ["next_step"],
        "impatient": ["acknowledge_concern", "next_step", "update_commitment"],
        "agitated": ["acknowledge_concern", "empathy", "calm", "reassurance", "next_step"],
        "angry": ["acknowledge_concern", "empathy", "calm", "reassurance", "next_step", "no_blame"],
        "extremely_angry": ["acknowledge_concern", "empathy", "apologize", "calm", "reassurance", "next_step", "no_blame"],
        "technical": ["technical_detail"],
        "non_technical": ["avoid_jargon"],
        "confused": ["avoid_jargon", "next_step", "concise"],
        "demanding": ["acknowledge_concern", "calm", "reassurance", "next_step"],
        "repeated_updates": ["acknowledge_concern", "update_commitment", "calm", "next_step"],
        "business_critical": ["business_impact", "reassurance", "next_step", "update_commitment"],
        "all_caps": ["calm", "acknowledge_concern", "empathy", "no_blame"],
        "blaming_company": ["calm", "no_blame", "acknowledge_concern", "empathy", "reassurance"],
    },
    "technical_level": {
        "non_technical": ["avoid_jargon"],
        "basic_technical": ["avoid_jargon"],
        "technical": ["technical_detail"],
        "highly_technical": ["technical_detail"],
    },
}

def expected_checks(ctx, profiles=None):
    """Ordered list of (check, reason) expected for this customer."""
    profiles = profiles or DEFAULT_PROFILES
    out = {}
    for p in ctx.get("personalities", []):
        for c in profiles["personality"].get(p, []):
            out.setdefault(c, C.label(p))
    lvl = ctx.get("technical_level")
    for c in profiles["technical_level"].get(lvl, []):
        out.setdefault(c, C.label(lvl))
    return list(out.items())


def evaluate(text, ctx, profiles=None):
    """Run the customer-profile checks. Returns (customer_handling score or None, results list)."""
    results = []
    for name, reason in expected_checks(ctx, profiles):
        ok, detail = CHECKS[name](text or "", ctx)
        results.append({"check": name, "label": C.label(name), "reason": reason, "passed": ok, "detail": detail})
    if not results:
        return None, results
    return round(sum(r["passed"] for r in results) / len(results), 3), results


def checker(text, ctx):
    """Callable for the 'language' matching method."""
    def run(name):
        fn = CHECKS.get(name)
        return fn(text or "", ctx) if fn else None
    return run
