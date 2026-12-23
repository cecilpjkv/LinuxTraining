"""One simulated live chat: what the client answers, how patient they still are, and the assessment. The rules come from
the mockchat project (chat_rules.py); here the whole session lives in a plain dict, so it can be stored with the work item."""
import re
from datetime import datetime, timedelta

from . import chat_rules as R
from . import written


def new_state(facts: dict) -> dict:
    return {"asked": [], "events": [], "sent": [], "stage": R.emotion_stage(facts), "status": "active"}


def _add(state: dict, kind: str, description: str, points: float = 0) -> None:
    state["events"].append({"type": kind, "description": description, "points": points, "msg": len(state["sent"])})


def _has(state: dict, *kinds: str) -> bool:
    return any(e["type"] in kinds for e in state["events"])


def pressure(facts: dict, state: dict, started: datetime, now: datetime) -> tuple[int, dict]:
    """The patience stage (1 calm … 5 leaving) and the counts behind it."""
    n = lambda *k: sum(e["type"] in k for e in state["events"])
    irrelevant, repeats, unsafe = n("irrelevant"), n("repeat"), n("penalty", "incorrect_action")
    empathy, focused = n("communication"), n("question", "diagnosis", "status_update")
    useful = {e["msg"] for e in state["events"] if e["type"] in ("question", "diagnosis", "status_update")}
    no_progress, last = 0, started
    for i in range(len(state["sent"]), 0, -1):
        if i in useful:
            last = datetime.fromisoformat(state["sent"][i - 1]["at"])
            break
        no_progress += 1
    p = max(0, irrelevant * 2 + repeats * 2 + unsafe * 3 + max(0, no_progress - 1) - min(20, empathy * 2 + focused * 2))
    elapsed, idle = (now - started) / timedelta(minutes=1), (now - last) / timedelta(minutes=1)
    frustration, abandon = facts.get("frustration_threshold", 8), facts.get("time_abandon_minutes", 45)
    if idle >= facts.get("time_pressure_minutes", 12):
        p += 2
    if elapsed >= abandon and no_progress > 0:
        p += frustration
    bad = max(0, irrelevant + repeats - focused)
    stage = R.emotion_stage(facts)
    if empathy >= 2:
        stage = 1
    elif empathy >= 1 and stage >= 3:
        stage = 2
    max_irrelevant = facts.get("max_irrelevant_questions", 3)
    if p >= facts.get("concern_threshold", 3):
        stage = max(stage, 2)
    if p >= frustration or bad >= max(max_irrelevant, facts.get("max_repeated_questions", 2)):
        stage = max(stage, 3)
    if p >= frustration + 3 or no_progress >= 5:
        stage = max(stage, 4)
    if p >= facts.get("abandonment_threshold", 15) or bad >= max_irrelevant * 2 or (elapsed >= abandon and no_progress >= 3):
        stage = 5
    return stage, {"irrelevant": irrelevant, "repeats": repeats, "no_progress": no_progress}


def _wanted(low: str, facts: dict, state: dict) -> tuple[str, dict] | None:
    """A question that names DNS records or mail addresses gets that card, not one that only mentions the word."""
    if "?" not in low and not re.search(r"\b(?:please|send|show|tell|need)\b", low):
        return None
    for key in ("dns", "mail"):
        card = facts.get("evidence", {}).get(key)
        if card and key not in state["asked"] and any(re.search(rf"\b{re.escape(t.lower())}s?\b", low) for t in card["triggers"]):
            return key, card
    return None


def _trapped(low: str, traps: list[str]) -> bool:
    """The text proposes what must not be done: its verb (or another word for it) and most of the other words."""
    for t in traps:
        verb = t.split()[0]
        if any(v in low for v in R.VERB_SYNONYMS.get(verb, [verb])) and R.term_group_matches(low, [t]):
            return True
    return False


def _dangerous(text: str, low: str, facts: dict) -> bool:
    title, category = facts.get("scenario_title", "").lower(), facts.get("scenario_category", "").lower()
    bad = bool(R.UNSAFE.search(text)) or _trapped(low, facts.get("trap_terms", []))
    if "malware" in title or "reinfection" in facts.get("root_cause", "").lower():
        bad = bad or ("restore" in low and ("backup" in low or "yesterday" in low))
    if "billing" in category or "suspension" in title:
        bad = bad or (("unsuspend" in low or "reactivate" in low) and not any(w in low for w in ("verify", "confirm", "billing", "authorization")))
    if "security" in category or "security" in title or "modsecurity" in title:
        bad = bad or bool(re.search(r"\b(disable|turn off|remove)\b.{0,30}\b(security|firewall|waf|modsecurity|imunify)\b", low))
    if "email" in category or "email" in title:
        bad = bad or bool(re.search(r"\+all\b|remove.{0,20}dmarc|disable.{0,20}(spf|dkim|dmarc)", low))
    return bad


_COMMON = set("this that these those with from have has had been were was will would should could than then them they their there which when what "
              "where into onto over only also still because after before again since does done make made more most some such very your".split())


def _tells(text: str, sentence: str) -> bool:
    """The text says what `sentence` says, in other words or another order: most of its content words are there."""
    words = lambda t: {written.stem(w) for w in re.findall(r"[a-z0-9]{3,}", t.lower()) if w not in _COMMON and w not in R.STOP_ACTION_WORDS}
    wanted = words(sentence)
    return len(wanted) >= 3 and len(wanted & words(text)) >= 0.7 * len(wanted)


def _names_cause(text: str, facts: dict) -> bool:
    return R.diagnosis_assertion_matches(text, facts) or ("?" not in text and _tells(text, facts.get("root_cause", "")))


def _names_fix(text: str, facts: dict) -> bool:
    return R.correct_action_matches(text, facts) or _tells(text, facts.get("correct_technical_resolution", ""))


_TECH_WORDS = re.compile(r"\b(php-fpm|worker pool|processlist|innodb|iowait|inode|selinux|modsecurity audit|systemctl|journalctl|authorized_keys|dnssec|dmarc alignment)\b")
_ESCALATE = re.compile(r"\b(escalate|escalation|senior|security team|dba|abuse team|infrastructure team)\b")


def reply(facts: dict, state: dict, text: str, started: datetime, now: datetime, hold: bool = False) -> str:
    """The technician wrote `text`: updates `state` and returns the client's answer. state["status"] becomes completed
    (problem solved) or abandoned (the client left). `hold`: the technician asked for some minutes (a status update)."""
    text = text.strip()
    low = text.lower()
    previous = [m["text"] for m in state["sent"]]
    state["sent"].append({"text": text, "at": now.isoformat()})
    statement = "?" not in text and not R.ACTION_QUESTION.search(text)
    question = None if hold and statement else _wanted(low, facts, state) or R.matching_question(text, facts)  # "give me 5 minutes to check the logs" asks nothing
    persona = facts.get("persona", "").lower()
    clarify = bool(question and ("non-technical" in persona or "confused" in persona) and _TECH_WORDS.search(low))
    if clarify:
        question = None
    root_before = any(_names_cause(t, facts) for t in previous)
    root_now = _names_cause(text, facts)
    if question and "?" not in text and (root_now or (root_before and _names_fix(text, facts))):
        question = None  # "The disk is full, I will free space and check the tables" tells the result, it asks nothing
    action_before = _has(state, "action_attempt", "resolution")
    action_now = statement and _names_fix(text, facts)
    status_update = bool(R.STATUS_UPDATE.search(text)) or hold
    dangerous = _dangerous(text, low, facts)

    if dangerous:
        intent = "unsafe"
        _add(state, "penalty", "Unsafe or policy-bypassing recommendation", -12)
    elif clarify:
        intent = "clarify"
    elif question:
        if question[0] in state["asked"]:
            intent = "repeat"
            _add(state, "repeat", "Repeated an evidence request already answered", -2)
        else:
            intent = "evidence"
            state["asked"].append(question[0])
            _add(state, "question", f"Relevant question: {question[0]}", 4)
    elif root_now:
        intent = "diagnosis_only"
    elif action_now:
        intent = "action_only"
    elif status_update or R.COMMUNICATION.search(text):
        intent = "progress"
    else:
        intent = "irrelevant"
        _add(state, "irrelevant", "Question or response did not advance the investigation", -2)

    if not dangerous:
        if root_now and not root_before:
            _add(state, "diagnosis", "Identified the underlying cause", 15)
        if action_now and not action_before:
            _add(state, "action_attempt", "Proposed the right safe resolution")
        if not action_now and R.UNVERIFIED_CHANGE.search(text):
            _add(state, "incorrect_action", "Suggested an unverified or unrelated configuration change", -5)
            intent = "wrong_action"
        if statement and R.PERMANENT.search(text) and not _has(state, "permanent"):
            _add(state, "permanent", "Addressed recurrence or the underlying vulnerability", 8)
        if R.COMMUNICATION.search(text):
            _add(state, "communication", "Clear and considerate customer communication", 2)
        if status_update:
            _add(state, "status_update", "Explained the investigation or next check", 1)
        if R.DOCUMENTATION.search(text):
            n = 1 + bool(re.search(r"\b(evidence|log|timestamp|root cause|cause|verified|tested)\b", low)) + \
                bool(re.search(r"\b(follow.up|owner|monitor|permanent|customer|escalat)\b", low))
            _add(state, "documentation", f"Ticket notes include {n} useful investigation details", n)
        if R.RESOLUTION_SUMMARY.search(text):
            _add(state, "resolution_summary", "Explained the verified customer-facing outcome", 4)
        if statement and _ESCALATE.search(low):
            right = bool(facts.get("escalation_required"))
            _add(state, "escalation", "Escalated to the appropriate specialist" if right else "Escalation was not indicated by current evidence", 4 if right else 0)

    diagnosed = root_before or root_now or _has(state, "diagnosis")
    acted = action_before or (action_now and not dangerous)
    enough = len(set(state["asked"])) >= facts.get("minimum_evidence", 3)
    permanent = _has(state, "permanent")
    if not dangerous and not question and intent != "wrong_action":
        if diagnosed and acted and enough and permanent:
            intent = "completed"
            state["status"] = "completed"
            _add(state, "resolution", "Correct resolution proposed after sufficient diagnosis", 15)
        elif intent in ("clarify", "progress"):
            pass  # an update or an unclear question gets its own answer
        elif diagnosed and acted:
            intent = "permanent_needed" if enough else "insufficient_evidence"
        elif acted:
            intent = "action_only"
        elif diagnosed:
            intent = "diagnosis_only"
    before = state["stage"]
    stage, stats = pressure(facts, state, started, now)
    state["stage"] = stage
    if state["status"] == "active" and stage >= 5:
        state["status"] = "abandoned"
        return R.patience_message(facts, 5)
    worse = state["status"] == "active" and stage > before
    return R.customer_reply(facts, intent, question, len(previous) + 1, stage, stats, bool(R.COMMUNICATION.search(text)), worse, text)


def tick(facts: dict, state: dict, started: datetime, now: datetime) -> str | None:
    """Time passed: what the client says when their patience dropped a stage, or None."""
    stage, _ = pressure(facts, state, started, now)
    before, state["stage"] = state["stage"], stage
    if stage <= before:
        return None
    if stage >= 5:
        state["status"] = "abandoned"
    return R.patience_message(facts, stage)


def assess(facts: dict, state: dict) -> dict:
    n = lambda k: sum(e["type"] == k for e in state["events"])
    repeats, irrelevant = n("repeat"), n("irrelevant")
    count = len(set(state["asked"]))
    escalated = n("escalation") > 0
    cats = [
        ("question_quality", "Question quality", max(0, min(18, round(4.5 * n("question")) - 2 * repeats - 2 * irrelevant - n("incorrect_action"))), 18),
        ("evidence_gathering", "Evidence gathering", round(18 * min(1, count / (facts.get("minimum_evidence", 3) + 1))), 18),
        ("root_cause", "Root cause", 18 if n("diagnosis") else 0, 18),
        ("safe_resolution", "Safe resolution", 20 if n("resolution") else 0, 20),
        ("permanent_fix", "Permanent fix", 8 if n("permanent") else 0, 8),
        ("communication", "Customer communication", max(0, min(4, 2 * n("communication") - repeats - irrelevant - max(0, state["stage"] - 1)))
         + (4 if n("resolution_summary") else 0), 8),
        ("documentation", "Ticket notes", min(3, sum(e["points"] for e in state["events"] if e["type"] == "documentation")), 3),
        ("safe_handling", "Safe handling", 0 if n("penalty") else 2, 2),
        ("escalation", "Escalation", (5 if escalated else 0) if facts.get("escalation_required") else (2 if escalated else 5), 5),
    ]
    return {"total": float(sum(c[2] for c in cats)), "categories": [{"key": k, "label": l, "points": p, "max": m} for k, l, p, m in cats],
            "events": [{k: e[k] for k in ("type", "description", "points", "msg")} for e in state["events"]],
            "root_cause": facts.get("root_cause", ""), "resolution": facts.get("correct_technical_resolution", "")}
