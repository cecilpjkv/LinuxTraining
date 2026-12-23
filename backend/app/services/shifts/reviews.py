"""Three separate opinions about the same work:

qa          the internal check list per item (first response, resolution, server, language, questions); it belongs to the
            score that decides whether a shift is passed
rate        the client's stars and comment, which also depend on the client's character and on how often they had to write again
complaints  what the owner holds against the technician: badly handled work, wrong escalations, overall delay"""
from ...content.characters import CHARACTERS
from ...content.ratings import CLOSING, REASONS
from ...models import Shift, WorkItem
from .. import written
from . import owner, proof

PASS = 70  # percent of a check
CHECKS = {"response": "Initial response given in time", "resolution": "Correct resolution given", "server": "Server fixed",
          "language": "Language correct", "questions": "Client's questions answered", "information": "Asked for the right information", "wording": "Own words, easy to understand", "proof": "Proof of the fix"}
WORDED = ("steps", "server", "chat")  # kinds whose replies a client reads
WORDING = {"robotic": "Sounds like a chatbot", "technical": "Too technical for this client"}
RESOLUTION = {"technical", "root_cause", "safe_resolution", "permanent_fix", "note"}  # categories that say what was solved
DELAY_MIN, DELAY_SHARE = 3, 1 / 3  # the owner complains about delay from this many late items and this share of all


def language(text: str, case: dict) -> float:
    """0..100: spelling and grammar, professional and clear wording; forbidden wording costs extra."""
    if not text.strip():
        return 0.0
    return 100 * max(0.0, written.wording(text, case) - sum(v["deduction"] for v in written.conduct(text)) / 100)


def qa(item: WorkItem, first: float) -> list[dict]:
    """`first`: 0..1, how punctual the first response was."""
    r = item.result
    said = "\n".join(m.body for m in item.messages if m.sender == ("note" if item.kind == "alert" else "staff"))
    out = {"response": 100 * first}
    if item.kind == "owner":
        out["resolution"] = item.quality
    else:
        cats = [c for c in r.get("categories", []) if c["key"] in RESOLUTION]
        most = sum(c["max"] for c in cats)
        out["resolution"] = 100 * sum(c["points"] for c in cats) / most if most and item.outcome == "resolved" else 0
    if item.kind in ("server", "alert"):
        out["server"] = next((100 * c["points"] / c["max"] for c in r["categories"] if c["key"] == "lab"), 0)
        out["resolution"] = min(out["resolution"], out["server"])  # "it works again" is no solution while the server is broken
    out["language"] = language(said, item.content)
    if r.get("asks"):
        out["questions"] = sum(a["percent"] for a in r["asks"]) / len(r["asks"])
    evidence = next((c for c in r.get("categories", []) if c["key"] == "evidence_gathering"), None)
    if r.get("info") or evidence:
        out["information"] = r["info"]["percent"] if r.get("info") else 100 * evidence["points"] / evidence["max"]
    if item.kind in WORDED and said:
        out["wording"] = max(0, 100 - 50 * len(item.state.get("wording", {})))
    if item.outcome == "resolved" and proof.needed(item):
        asked = any(a["kind"] == "proof" for a in item.state.get("asks", []))
        out["proof"] = 0 if not proof.given(item) else 50 if asked else 100  # 50: only after the client had asked for it
    return [{"key": k, "label": CHECKS[k], "percent": round(out[k]), "passed": out[k] >= PASS} for k in CHECKS if k in out]


def qa_summary(items: list[WorkItem]) -> dict:
    """check -> how many items passed it."""
    out: dict = {}
    for i in items:
        for c in (i.result or {}).get("qa", []):
            row = out.setdefault(c["key"], {"label": c["label"], "passed": 0, "count": 0})
            row["count"] += 1
            row["passed"] += c["passed"]
    return {k: out[k] for k in CHECKS if k in out}


def follow_ups(item: WorkItem) -> int:
    """How often the client had to write again although it was the technician's turn, or because an answer did not help."""
    return item.nudges + sum(bool(a.get("repeated")) for a in item.state.get("asks", []))


def rate(item: WorkItem) -> dict:
    """The client's own view: 1 to 5 stars and a comment with the reasons."""
    r, bad, good = item.result, [], []
    who = CHARACTERS[item.content.get("character", "simple")]
    if item.outcome in ("missed", "left", "cancelled"):
        bad, stars = [item.outcome], 1
    else:
        if item.outcome != "resolved" or item.quality < 30:
            bad.append("unsolved")
        elif item.quality < 60:
            bad.append("partly")
        else:
            good.append("solved")
        if r.get("violations"):
            bad.append("rude")
        wording = list(item.state.get("wording", {}))
        bad += wording
        asks = r.get("asks", [])
        if any(not a["percent"] for a in asks):
            bad.append("unanswered")
        elif asks:
            good.append("explained")
        if item.first_reply_at and item.first_reply_at <= item.reply_due_at:
            good.append("fast")
        else:
            bad.append("slow_first")
        if follow_ups(item) > who["follow_ups"]:
            bad.append("follow_ups")
        elif not item.nudges:
            good.append("informed")
        if item.outcome == "resolved" and item.result["late"]:
            bad.append("late")
        stars = 1 + round(4 * ((1 - who["speed"]) * item.quality + who["speed"] * item.timeliness + who["bonus"]) / 100)
        stars -= ("rude" in bad) + ("follow_ups" in bad) + bool(wording)
        if "unsolved" in bad:
            stars = min(stars, 2)
        elif bad:
            stars = min(stars, 4)
        if item.outcome == "resolved" and proof.needed(item) and not proof.given(item):
            bad, stars = ["no_proof", *bad], 1
        stars = max(1, min(5, stars))
    if "follow_ups" in bad:  # what annoyed them most comes right after an unsolved problem
        bad.sort(key=lambda k: {"no_proof": 0, "unsolved": 0, "robotic": 1, "technical": 1, "follow_ups": 1}.get(k, 2))
    reasons = bad[:2] if stars <= 2 else good[:1] + bad[:1] if bad else good[:2]
    return {"stars": stars, "comment": " ".join([REASONS[k] for k in reasons] + [CLOSING[stars]]),
            "client": f"{who['label']} client, {who['about']}", "follow_ups": follow_ups(item)}


def _handling(i: WorkItem) -> str | None:
    no, client, r = owner.number(i), i.customer_name, i.result or {}
    if i.kind == "owner":
        return "I wrote to you and you did not answer me." if i.outcome == "missed" or not i.first_reply_at else None
    if i.outcome == "left":
        return f"{client} gave up in {no} because nobody answered."
    if i.outcome == "cancelled":
        return f"{client} cancelled because {no} was not solved."
    if not i.first_reply_at:
        return f"Nobody took care of {no}" + (f" from {client}." if client else ".")
    if r.get("violations"):
        return f"The tone towards {client} in {no} was not acceptable."
    if i.outcome != "resolved":
        return f"{no} was left unfinished."
    if i.outcome == "resolved" and proof.needed(i) and not proof.given(i):
        return f"{client} says you are lying in {no}: you sent no proof that it was fixed."
    if any(c["key"] == "server" and not c["passed"] for c in r.get("qa", [])):
        return f"{no} was closed although the server was not repaired properly."
    if (r.get("rating") or {}).get("stars", 5) <= 2:
        return f"{client} is not satisfied with {no}: {r['rating']['stars']} of 5 stars."
    return None


def _escalation(i: WorkItem) -> str | None:
    p, about = i.state.get("points", {}), i.subject.split(" about ")[-1]
    if not p.get("case"):
        return f"You went to management about {about} without me." if i.state["category"] == "management" else f"You escalated {about} although it was yours to solve."
    if p["case"] < 1:
        return f"You escalated {about} again after I had decided it."
    if not p.get("category"):
        return f"You sent me {about} as the wrong kind of escalation."
    if p.get("info", 0) < 1:
        return f"Your escalation about {about} did not have all the information."
    return None


def late(items: list[WorkItem]) -> tuple[int, int]:
    """(late first responses, items where that can be said) among the work for clients and monitoring."""
    work = [i for i in items if i.kind != "owner" and i.status != "scheduled" and i.outcome != "lab_failed"]
    return sum(i.first_reply_at is None and i.status == "closed" or bool(i.first_reply_at) and i.first_reply_at > i.reply_due_at for i in work), len(work)


def complaints(shift: Shift) -> list[dict]:
    """The owner's complaints about finished work: [{kind: handling|escalation|wording|delay, text}]."""
    done = [i for i in shift.items if i.status == "closed" and i.score is not None]
    out = []
    for i in done:
        mine = i.state.get("by_tech")
        text = _escalation(i) if mine else _handling(i)
        if text:
            out.append({"kind": "escalation" if mine else "handling", "text": text})
        if i.state.get("wording"):
            fault = " and ".join(owner.FAULTS[k] for k in owner.FAULTS if k in i.state["wording"])
            out.append({"kind": "wording", "text": f"{i.customer_name} complained about your wording in {owner.number(i)}: it {fault}. I raised this to management."})
        if any(a.get("unapproved") for a in i.state.get("asks", [])):
            out.append({"kind": "escalation", "text": f"You decided a request in {owner.number(i)} yourself instead of asking me."})
    if shift.status != "active":
        slow, n = late(done)
        unsolved = sum(i.outcome == "resolved" and i.result.get("late", False) for i in done if i.kind != "owner")
        if slow + unsolved >= DELAY_MIN and (slow + unsolved) / n >= DELAY_SHARE:
            out.append({"kind": "delay", "text": f"Overall we were too slow: {slow} of {n} first responses came late or not at all, and {unsolved} solutions came too late."})
    return out
