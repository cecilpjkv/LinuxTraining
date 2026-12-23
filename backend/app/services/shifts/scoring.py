"""Scores of a shift. Every item: 70% quality (was it done right) + 30% timeliness (was the client or the monitoring kept
waiting). The shift is the average, with Docker repairs counting double because they take the longest."""
from datetime import datetime

from ...models import Shift, WorkItem
from .. import chat_engine, written
from . import escalation, owner, reviews, skills

QUALITY = 0.7
WEIGHT = {"steps": 1, "chat": 1, "owner": 1, "server": 2, "alert": 2}
ASK_SHARE = 0.25  # of a ticket's quality when the client asked something back
LANGUAGE_SHARE = 0.1  # of a chat's quality
INFO_SHARE = 0.2  # of a ticket that began with too little information: did they ask for what was missing?
WORDING_POINTS = 10  # off the quality for replies like from a chatbot, and for replies the client cannot follow
LAB_SHARE = 0.8  # of a repair's quality; the rest is the closing message


def on_time(done, start, due) -> float:
    """1 until the target, falling to 0 at twice the target."""
    if done is None:
        return 0.0
    if done <= due:
        return 1.0
    target = max((due - start).total_seconds(), 1)
    return max(0.0, 1 - (done - due).total_seconds() / target)


def solved_at(item: WorkItem) -> datetime:
    """The last answer the client needed, not the moment they said thanks."""
    at = item.state.get("solved_at")
    return datetime.fromisoformat(at) if at else item.closed_at


def timeliness(item: WorkItem) -> list[dict]:
    first = on_time(item.first_reply_at, item.arrives_at, item.reply_due_at)
    solved = item.outcome == "resolved"
    done = 0.0 if not solved else 1.0 if solved_at(item) <= item.due_at else 0.5
    calm = 0.0 if item.first_reply_at is None or item.outcome in ("left", "cancelled") else max(0.0, 1 - item.nudges / 3)
    if item.kind == "chat":
        parts = [("Chat picked up", 40, first), ("Solved in time", 30, done), ("Client not left waiting", 30, calm)]
    elif item.kind == "owner":
        parts = [("First response", 60, first), ("Owner not left waiting", 40, calm)]
    elif item.kind == "alert":
        parts = [("Alert acknowledged", 50, first), ("Repaired in time", 50, done)]
    else:
        parts = [("First reply", 40, first), ("Solved in time", 40, done), ("Client kept informed", 20, calm)]
    return [{"label": l, "max": m, "points": round(m * f, 1)} for l, m, f in parts]


def score_item(item: WorkItem) -> None:
    """Fills quality, timeliness, score and result of a closed item (a lab must be graded before)."""
    staff = [m for m in item.messages if m.sender == "staff"]
    said = "\n".join(m.body for m in staff)
    resolved = item.outcome == "resolved"
    res: dict = {}
    quality = 0.0
    if item.kind == "steps":
        if resolved:
            limit = (item.due_at - item.arrives_at).total_seconds()
            solution = next(m.body for m in staff if m.id == item.state.get("solution_id", staff[-1].id))
            res = written.evaluate(solution, item.content, (solved_at(item) - item.arrives_at).total_seconds(), limit, said)
            quality = res["total"]
    elif item.kind == "chat":
        if item.first_reply_at:
            res = chat_engine.assess(item.content, item.state)
            wording = reviews.language(said, item.content)
            res["categories"].append({"key": "language", "label": "Language", "points": round(LANGUAGE_SHARE * wording, 1), "max": round(100 * LANGUAGE_SHARE)})
            quality = (1 - LANGUAGE_SHARE) * res["total"] + LANGUAGE_SHARE * wording
    elif item.state.get("by_tech"):
        points = item.state["points"]
        res = {"categories": [{"key": k, "label": label, "points": round(m * points.get(k, 0), 1), "max": m} for k, label, m in escalation.CHECKS],
               "violations": written.conduct(said)}
        quality = max(0.0, sum(c["points"] for c in res["categories"]) - sum(v["deduction"] for v in res["violations"]))
    elif item.kind == "owner":
        wanted, got = owner.CHECKS[item.state["topic"]], set(item.state.get("got", []))
        each = 100 / len(wanted)
        res = {"categories": [{"key": k, "label": owner.LABELS[k], "points": round(each if k in got else 0, 1), "max": round(each, 1)} for k in wanted],
               "violations": written.conduct(said)}
        quality = max(0.0, each * len(got) - sum(v["deduction"] for v in res["violations"]))
    else:
        a = item.attempt
        lab = 100 * a.score.total / a.score.maximum if a and a.score and a.score.maximum else 0.0
        note = 0.0
        if resolved:
            if item.kind == "alert":
                notes = [m for m in item.messages if m.sender == "note"]
                note = min(1.0, len(notes[-1].body.split()) / 8) * (50 + reviews.language(notes[-1].body, item.content) / 2) if notes else 0.0
            else:
                note = 100 * written.language_quality(said, item.content)
        quality = LAB_SHARE * lab + (1 - LAB_SHARE) * note
        res = {"categories": [{"key": "lab", "label": "Server repaired", "points": round(LAB_SHARE * lab, 1), "max": 80},
                              {"key": "note", "label": "Handover note" if item.kind == "alert" else "Closing reply", "points": round((1 - LAB_SHARE) * note, 1), "max": 20}],
               "breakdown": a.score.breakdown if a and a.score else []}
    if item.kind == "server" and (bad := written.conduct(said)):
        res["violations"] = bad
        quality = max(0.0, quality - sum(v["deduction"] for v in bad))
    info = item.content.get("info") if item.kind == "steps" else None
    if info:
        asked = item.state.get("info_asked", [])
        needed = [i for i in info if i["needed"]]
        share = sum(i["key"] in asked for i in needed) / len(needed)
        if resolved:
            quality = (1 - INFO_SHARE) * quality + INFO_SHARE * 100 * share
        res["info"] = {"percent": round(100 * share), "topics": [{"label": i["label"], "answer": i["answer"], "needed": i["needed"], "asked": i["key"] in asked} for i in info]}
    wording = item.state.get("wording") if item.kind in reviews.WORDED else None
    if wording:
        res["wording"] = [{"kind": k, "label": reviews.WORDING[k], "found": found, "deduction": WORDING_POINTS} for k, found in wording.items()]
        quality = max(0.0, quality - WORDING_POINTS * len(wording))
    asks = item.state.get("asks") if item.kind in ("steps", "server") else None
    if asks:
        share = sum(a.get("score", 0) if a.get("done") else 0 for a in asks) / len(asks)
        quality = (1 - ASK_SHARE) * quality + ASK_SHARE * 100 * share
        res["asks"] = [{"question": a["q"], "expected": a["expected"], "percent": round(100 * a.get("score", 0)) if a.get("done") else 0,
                        "repeated": bool(a.get("repeated")), "unapproved": bool(a.get("unapproved"))} for a in asks]
    parts = timeliness(item)
    item.quality = round(quality, 1)
    item.timeliness = round(sum(p["points"] for p in parts), 1)
    item.score = round(QUALITY * item.quality + (1 - QUALITY) * item.timeliness, 1)
    item.result = {**res, "timeliness": parts, "late": resolved and solved_at(item) > item.due_at}
    item.result["qa"] = reviews.qa(item, on_time(item.first_reply_at, item.arrives_at, item.reply_due_at))
    if item.kind not in ("alert", "owner"):  # only clients rate
        item.result["rating"] = reviews.rate(item)


def average_rating(items: list[WorkItem]) -> float | None:
    stars = [i.result["rating"]["stars"] for i in items if (i.result or {}).get("rating")]
    return round(sum(stars) / len(stars), 1) if stars else None


RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


def right_order(items: list[WorkItem]) -> tuple[int, int]:
    """How often the technician picked the most urgent thing: (right, all) first responses made while other work was
    also waiting. Waiting means arrived at least 20 seconds earlier and not answered yet."""
    right = total = 0
    for i in items:
        t = i.first_reply_at
        if not t or (i.state or {}).get("by_tech"):
            continue
        others = [o for o in items if o is not i and (t - o.arrives_at).total_seconds() >= 20
                  and (o.first_reply_at or o.closed_at) and (o.first_reply_at or o.closed_at) > t]
        if others:
            total += 1
            right += all(RANK[o.priority] >= RANK[i.priority] for o in others)
    return right, total


def peak_parallel(items: list[WorkItem]) -> int:
    """The most items the technician had in hand at one moment."""
    edges = []
    for i in items:
        if i.first_reply_at and i.closed_at and i.closed_at > i.first_reply_at:
            edges += [(i.first_reply_at, 1), (i.closed_at, -1)]
    best = cur = 0
    for _, d in sorted(edges):
        cur += d
        best = max(best, cur)
    return best


def score_shift(shift: Shift) -> None:
    items = [i for i in shift.items if i.status == "closed"]
    counted = [i for i in items if i.score is not None]
    weight = sum(WEIGHT[i.kind] for i in counted)
    shift.score = round(sum(WEIGHT[i.kind] * i.score for i in counted) / weight, 1) if weight else None
    shift.passed = shift.score >= shift.config["pass_score"] if weight else None
    waits = [(i.first_reply_at - i.arrives_at).total_seconds() for i in items if i.first_reply_at and not i.state.get("by_tech")]
    late = [i for i in counted if i.outcome != "resolved" or solved_at(i) > i.due_at]
    right, choices = right_order(items)
    kinds = {}
    for k in WEIGHT:
        mine = [i for i in counted if i.kind == k]
        if mine:
            kinds[k] = {"count": len(mine), "resolved": sum(i.outcome == "resolved" for i in mine),
                        "score": round(sum(i.score for i in mine) / len(mine), 1)}
    shift.summary = {
        "items": len(items), "resolved": sum(i.outcome == "resolved" for i in items), "kinds": kinds,
        "first_reply_seconds": round(sum(waits) / len(waits)) if waits else None,
        "late_replies": sum(1 for i in counted if i.first_reply_at is None or i.first_reply_at > i.reply_due_at),
        "late_resolutions": len(late), "priority_right": right, "priority_choices": choices,
        "escalations": sum(bool(i.state.get("by_tech")) for i in items),
        "escalations_right": sum(bool(i.state.get("by_tech")) and i.outcome == "resolved" for i in items),
        "unapproved": sum(bool(a.get("unapproved")) for i in items for a in i.state.get("asks", [])),
        "nudges": sum(i.nudges for i in items), "lost_chats": sum((i.kind == "chat" or i.content.get("channel") == "chat") and i.outcome in ("missed", "left", "cancelled") for i in items),
        "cancelled": sum(i.outcome == "cancelled" for i in items),
        "rating": average_rating(items), "qa": reviews.qa_summary(counted), "skills": skills.measure(counted, right, choices), "complaints": reviews.complaints(shift), "peak_parallel": peak_parallel(items),
    }
    m = shift.summary
    shift.summary = {**m, "advice": skills.advice(m["qa"], m["skills"], len(counted), m["late_replies"], m["nudges"], right, choices)}
