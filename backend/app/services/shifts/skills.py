"""What a shift says about the technician: typing, analytical and technical ability, what to improve and where to get faster.

analytical  asked for the right information, named the real cause, took the most urgent work first
technical   correct solutions and repaired servers
typing      words typed and the speed while typing (pauses do not count); measured in the browser, pasted text is left out"""
from ...models import WorkItem

PASS = 0.7  # below this share of passed checks a check becomes advice
SLOW_TYPING, FAST_ENOUGH = 30, 45  # words per minute
IMPROVE = {
    "resolution": "Name the cause and what was changed in every solution. Read the findings again before you send it.",
    "server": "Check the repaired service yourself, also after a restart, before you close the ticket or alert.",
    "information": "Ask for the domain, the exact error, the time it started and what was changed before you look for a solution.",
    "language": "Read every reply once more before you send it: spelling, whole sentences, a friendly tone.",
    "questions": "Answer every question in the client's message, one after the other.",
    "wording": "Write in your own simple words about this client's case, without template phrases and without jargon.",
    "proof": "Attach a proof to every fix: the output of curl, a log line or a test mail.",
}
KINDS = {"steps": "tickets", "server": "server repairs", "chat": "chats", "alert": "alerts"}


def record(item: WorkItem, chars: int, ms: int) -> None:
    """Adds what was typed for one message; impossible values are cut."""
    chars = max(0, min(chars, 8000))
    if chars:
        old = item.state.get("typed", {"chars": 0, "ms": 0})
        item.state = {**item.state, "typed": {"chars": old["chars"] + chars, "ms": old["ms"] + max(ms, chars * 40)}}


def typing(chars: int, ms: int) -> dict:
    words = round(chars / 5)  # the usual measure: five characters are a word
    return {"words": words, "chars": chars, "ms": ms, "speed": round(words / (ms / 60000)) if words >= 10 and ms else None}


def _mean(values: list[float]) -> int | None:
    return round(sum(values) / len(values)) if values else None


def measure(items: list[WorkItem], right: int, choices: int) -> dict:
    """The abilities shown in one shift, each 0..100 or None if nothing showed it."""
    asked, cause, technical = [], [], []
    for i in items:
        checks = {c["key"]: c["percent"] for c in (i.result or {}).get("qa", [])}
        if i.kind == "owner":
            continue
        asked += [checks["information"]] if "information" in checks else []
        cause += [100 * c["points"] / c["max"] for c in i.result.get("categories", []) if c["key"] == "root_cause"]
        technical += [checks[k] for k in ("resolution", "server") if k in checks]
    parts = [m for m in (_mean(asked), _mean(cause), round(100 * right / choices) if choices else None) if m is not None]
    typed = [i.state["typed"] for i in items if i.state.get("typed")]
    took: dict = {}
    for i in items:
        if i.kind in KINDS and i.outcome == "resolved" and i.first_reply_at:
            row = took.setdefault(i.kind, {"count": 0, "late": 0})
            row["count"] += 1
            row["late"] += bool(i.result.get("late"))
    return {"analytical": _mean(parts), "technical": _mean(technical), "typing": typing(sum(t["chars"] for t in typed), sum(t["ms"] for t in typed)), "solved": took}


def advice(checks: dict, skills: dict, items: int, late_replies: int, nudges: int, right: int, choices: int) -> dict:
    """{improve, faster}: at most three sentences each, the weakest point first. `checks`: key -> {passed, count}."""
    share = {k: c["passed"] / c["count"] for k, c in checks.items() if c["count"]}
    improve = [IMPROVE[k] for k in sorted(share, key=share.get) if k in IMPROVE and share[k] < PASS]
    if choices and right / choices < PASS:
        improve.insert(1, "Look at the priorities before you start something: urgent chats and critical alerts come before old, calm tickets.")
    faster = []
    if items and late_replies / items > 1 - PASS:
        faster.append(f"Send a short first answer at once: {late_replies} of {items} first responses came too late.")
    for kind, row in sorted(skills.get("solved", {}).items(), key=lambda kv: -kv[1]["late"] / kv[1]["count"]):
        if row["late"] / row["count"] > 1 - PASS:
            faster.append(f"Solve {KINDS[kind]} faster: {row['late']} of {row['count']} were solved too late.")
    if items and nudges / items >= 1:
        faster.append("Tell clients when they will hear from you, then keep that time. They had to ask for news too often.")
    speed = skills.get("typing", {}).get("speed")
    if speed and speed < FAST_ENOUGH:
        faster.append(f"Practise typing: {speed} words per minute" + (" slows down every chat." if speed < SLOW_TYPING else f", {FAST_ENOUGH} is a good goal."))
    return {"improve": improve[:3], "faster": faster[:3]}


def together(shifts: list[dict]) -> dict:
    """The skills of several shift summaries as one."""
    all_ = [s["skills"] for s in shifts if s.get("skills")]
    took: dict = {}
    for s in all_:
        for k, row in s["solved"].items():
            t = took.setdefault(k, {"count": 0, "late": 0})
            t["count"], t["late"] = t["count"] + row["count"], t["late"] + row["late"]
    return {"analytical": _mean([s["analytical"] for s in all_ if s["analytical"] is not None]), "technical": _mean([s["technical"] for s in all_ if s["technical"] is not None]),
            "typing": typing(sum(s["typing"]["chars"] for s in all_), sum(s["typing"]["ms"] for s in all_)), "solved": took}
