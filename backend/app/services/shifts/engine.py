"""Running a shift: work arrives, clients chase, chats lose patience, Docker repairs are graded, the shift ends.

advance() brings one shift up to date with the clock. The scheduler calls it every few seconds and every request calls it
first, so nothing depends on an open browser. All changes are made with the shift row locked. Anything that ends or grades
a lab uses its own database session, so it runs after our commit (the returned callbacks), never under the lock."""
import logging
import random
import re
from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from ...content import followups
from ...content.characters import CHARACTERS
from ...models import Scenario, Shift, TrainingAttempt, User, WorkItem, WorkMessage
from .. import chat_engine, chat_rules, settings_store, written
from ..scheduler import ACTIVE, ENDED, now as clock, scheduler
from . import dialogue, escalation, owner, planner, profiles, proof, reviews, scoring, skills

log = logging.getLogger("shifts")

LAB_KINDS = ("server", "alert")
CHAT_SILENCE = timedelta(seconds=90)
CHAT_MISSED = timedelta(minutes=5)
MAX_CHASES = 6

WAIT = {"calm": 1.6, "normal": 1.0, "tense": 0.7, "furious": 0.5}  # how long a client stays quiet, by their mood
CHASE_MINUTES = {"urgent": 4, "high": 6, "medium": 8, "low": 10}  # silence before the client asks for an update (normal mood)

CHASES = [  # each one is angrier than the one before; the mood decides where a client starts
    "Hi, just checking in: is there any news on my ticket?",
    "Hello, is there any update on this? I haven't heard anything yet.",
    "Could someone please tell me what is happening with this ticket?",
    "I'm still waiting. What have you found so far, and how long will this take?",
    "This is getting frustrating. I keep asking and nobody tells me anything.",
    "I need a proper answer now. Please escalate this if you can't help me.",
    "I'm very disappointed with this support. I want to know who is responsible for my ticket.",
    "If I don't get an answer right now, I will cancel everything and move to another provider!",
]
CANCELS = ("steps", "server", "chat")  # kinds whose client gives up when the resolution time is over
CHASE_FROM = {"calm": 0, "normal": 1, "tense": 3, "furious": 4}
BROKEN_PROMISE = ["You said you would get back to me in {m} minutes. Is there any news?",
                  "The {m} minutes you asked for are over. What did you find?"]
CHAT_SILENT = ["Are you still there?", "Hello? I'm still waiting for your answer."]
CHAT_RINGING = ["Hello? Is anyone there?", "I've been waiting for a while now. Can somebody help me?"]

_MINUTES = re.compile(r"\b(?:give me|in|within|next|need|take|hold(?: on)?(?: for)?|allow(?: me)?|wait)\b(?![^.?!]*\b(?:last|past)\b)[^.?!\d]{0,25}(\d{1,2})"
                      r"(?:\s*(?:-|–|to)\s*(\d{1,2}))?\s*min", re.I)
_MOMENT = re.compile(r"\b(?:give me|need|take|wait|hold on(?: for)?|in|allow me)\s+(?:just\s+)?(?:a|one)\s+(?:(few|couple(?: of)?)\s+)?(?:more\s+)?(minutes?|moments?|seconds?)\b", re.I)


def promised_minutes(text: str) -> int | None:
    """The time the technician asked the client for: "I'll update you in 10 minutes" -> 10."""
    m = _MINUTES.search(text)
    if m:
        return max(1, int(m.group(2) or m.group(1)))
    m = _MOMENT.search(text)
    return (3 if m.group(1) else 2) if m else None


# --- small helpers ---

def say(item: WorkItem, sender: str, body: str, at: datetime) -> None:
    item.messages.append(WorkMessage(sender=sender, body=body, at=at))
    if sender in ("customer", "system"):
        item.unread = True


def keep(item: WorkItem, **values) -> None:
    item.state = {**item.state, **values}  # a new dict: JSON columns do not notice changes inside


def lock(db: Session, shift_id: int) -> Shift | None:
    db.expire_all()  # the items must be read again under the lock: the scheduler may have changed them meanwhile
    return db.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())


def _mood(item: WorkItem) -> str:
    return item.shift.config["chat_mood" if is_chat(item) else "owner_mood" if item.kind == "owner" else "ticket_mood"]


def is_chat(item: WorkItem) -> bool:
    """A live chat; those about a broken website come with a server, like a server ticket."""
    return item.kind == "chat" or item.content.get("channel") == "chat"


def _soon(item: WorkItem, at: datetime, low: int = 20, high: int = 60) -> str:
    """When the client writes back: in a chat much sooner than in a ticket."""
    seconds = random.randint(low, high)
    return (at + timedelta(seconds=max(4, seconds // 4) if is_chat(item) else seconds)).isoformat()


def _patience(item: WorkItem) -> float:
    f = WAIT[_mood(item)] * CHARACTERS[item.content.get("character", "simple")]["patience"]
    return f * 0.7 if set(item.content.get("personality", [])) & {"repeated_updates", "impatient", "demanding"} else f


def _chase_after(item: WorkItem) -> timedelta:
    return (CHAT_SILENCE if is_chat(item) else timedelta(minutes=CHASE_MINUTES[item.priority])) * _patience(item)


def close(item: WorkItem, outcome: str, at: datetime) -> None:
    item.status, item.outcome, item.closed_at, item.next_nudge_at = "closed", outcome, at, None
    item.unread = outcome in ("missed", "left", "cancelled", "lab_failed")


# --- the clock ---

def advance(db: Session, shift_id: int, at: datetime | None = None) -> Shift | None:
    at = at or clock()
    shift = lock(db, shift_id)
    after: list[Callable] = []
    if shift and shift.status != "completed":
        if shift.status == "active":
            _owner_comes_early(shift, at)
            for item in sorted(shift.items, key=lambda i: (i.kind == "owner", i.arrives_at)):  # the owner sees what happened to the rest
                _advance_item(db, shift, item, at, after)
            if at >= shift.ends_at:
                _finish(shift, shift.ends_at, "the shift is over", after)
            elif shift.items and all(i.status == "closed" for i in shift.items):
                _finish(shift, at, "all work done", after)
        _settle(db, shift, at)
    db.commit()
    for f in after:
        f()
    return shift


def advance_all(db: Session) -> None:
    for sid in db.scalars(select(Shift.id).where(Shift.status != "completed")).all():
        try:
            advance(db, sid)
        except Exception:  # one broken shift must not stop the others
            db.rollback()
            log.exception("shift %s could not be advanced", sid)


def _advance_item(db: Session, shift: Shift, item: WorkItem, at: datetime, after: list[Callable]) -> None:
    if item.status == "scheduled":
        if item.arrives_at > at or _must_wait(shift, item, at):
            return
        if item.kind == "owner":
            _settle(db, shift, at)  # ratings the owner may complain about
            _owner_writes(shift, item, at)
        else:
            _arrive(item)
    if item.kind in LAB_KINDS:
        _sync_lab(db, shift, item, at)
    if item.kind in ("steps", "server") and item.status != "closed" and item.state.get("client_at") and at >= datetime.fromisoformat(item.state["client_at"]):
        _client_writes(item, at)
    if item.kind in CANCELS and item.status != "closed":
        _may_cancel(item, at)
    if item.status == "closed" or not item.next_nudge_at or at < item.next_nudge_at:
        if item.kind == "chat" and item.status == "active":
            _chat_patience(item, at)
        return
    if item.kind == "chat" or item.status == "ringing":
        _chat_silence(item, at)
    elif item.kind == "owner":
        _owner_insists(shift, item, at)
    elif item.kind == "alert":
        item.nudges += 1
        say(item, "system", f"NOTIFICATION {item.nudges + 1}: {item.subject} is still {item.content['severity'].upper()} - {item.content['output']}", at)
        item.next_nudge_at = at + timedelta(minutes=5) if item.nudges < MAX_CHASES else None
    else:
        minutes = item.state.get("promise")
        body = BROKEN_PROMISE[item.nudges % 2].format(m=minutes) if minutes else CHASES[min(CHASE_FROM[_mood(item)] + item.nudges, len(CHASES) - 1)]
        item.nudges += 1
        say(item, "customer", body, at)
        item.status = "customer_reply" if item.first_reply_at else "open"
        keep(item, promise=None)
        item.next_nudge_at = at + _chase_after(item) if item.nudges < MAX_CHASES else None


def _must_wait(shift: Shift, item: WorkItem, at: datetime) -> bool:
    """The mode limits how many tickets or chats are open at a time: the next one comes when there is room."""
    if item.kind in ("alert", "owner"):
        return False
    limit = shift.config.get("chats_open" if is_chat(item) else "tickets_open", 0)
    if limit and sum(i.kind not in ("alert", "owner") and is_chat(i) == is_chat(item) and i.status not in ("scheduled", "closed") for i in shift.items) >= limit:
        if not item.state.get("held"):
            keep(item, held=True)
        return True
    if item.state.get("held"):
        if shift.ends_at - at < timedelta(minutes=profiles.LAST_CALL):
            return True  # too late to be solved: it does not come any more
        late = at - item.arrives_at
        item.arrives_at, item.reply_due_at, item.due_at = at, item.reply_due_at + late, min(item.due_at + late, shift.ends_at)
        keep(item, held=False)
    return False


def _may_cancel(item: WorkItem, at: datetime) -> None:
    """Not solved in time: the client says so, waits a little longer, then cancels and closes the ticket or chat."""
    grace = item.shift.config.get("cancel_after", 0)
    if not grace or at < item.due_at or item.state.get("solution_id"):
        return
    if not item.state.get("warned"):
        keep(item, warned=at.isoformat(), promise=None)
        say(item, "customer", random.choice(followups.CANCEL_WARNING).format(m=grace), at)
        if item.status == "answered":
            item.status = "customer_reply"
        if item.status != "ringing":
            item.next_nudge_at = None  # the next thing they say is that they cancel
        return
    if item.state.get("promise") and item.next_nudge_at and at < item.next_nudge_at:
        return  # they agreed to wait for the minutes the technician asked for
    if at >= max(item.due_at, datetime.fromisoformat(item.state["warned"])) + timedelta(minutes=grace):
        _cancel(item, random.choice(followups.CANCEL), at)


def _cancel(item: WorkItem, text: str, at: datetime) -> None:
    say(item, "customer", text.format(what="chat" if is_chat(item) else "ticket"), at)
    if item.kind == "chat":
        keep(item, status="abandoned")
    close(item, "cancelled", at)


def _still_broken(db: Session, item: WorkItem) -> bool | None:
    """After the closing message: did the check of the server fail? None: it is still being checked."""
    a = db.get(TrainingAttempt, item.attempt_id) if item.kind == "server" and item.attempt_id else None
    if not a:
        return False
    if a.status not in ENDED:
        return None
    return a.status != "failed" and bool(a.score) and not a.score.passed


def _arrive(item: WorkItem) -> None:
    at = item.arrives_at
    if item.kind == "chat":
        item.status, item.next_nudge_at = "ringing", item.reply_due_at
        say(item, "customer", item.content["initial_message"], at)
    elif item.kind == "alert":
        item.status, item.next_nudge_at = "firing", item.reply_due_at
        say(item, "system", f"{item.content['severity'].upper()}: {item.subject} - {item.content['output']}", at)
    else:
        item.status, item.next_nudge_at = "ringing" if is_chat(item) else "open", item.reply_due_at
        say(item, "customer", item.content["customer_message"], at)


def _owner_comes_early(shift: Shift, at: datetime) -> None:
    """All other work is done: the owner's remaining messages do not keep the technician waiting."""
    if any(i.status != "closed" for i in shift.items if i.kind != "owner") or any(i.status not in ("scheduled", "closed") for i in shift.items):
        return
    coming = next((i for i in shift.items if i.status == "scheduled"), None)
    if coming and coming.arrives_at > at:
        early = coming.arrives_at - at
        coming.arrives_at, coming.reply_due_at, coming.due_at = at, coming.reply_due_at - early, coming.due_at - early


def _owner_target(shift: Shift, item: WorkItem) -> WorkItem | None:
    return next((i for i in shift.items if i.id == item.state.get("target")), None)


def _owner_writes(shift: Shift, item: WorkItem, at: datetime) -> None:
    kind, target = (item.state["topic"], _owner_target(shift, item)) if item.state.get("topic") else owner.topic(shift, item, at, random)
    item.state = {**item.state, "topic": kind, "target": target.id if target else None, "got": []}
    say(item, "customer", owner.opening(kind, target, _mood(item), random, reviews.late(shift.items)), item.arrives_at)
    item.status, item.next_nudge_at = "customer_reply", item.reply_due_at


def _owner_insists(shift: Shift, item: WorkItem, at: datetime) -> None:
    if item.state.get("decision_due"):
        about = _owner_target(shift, item)
        ask = escalation.request_of(about)
        _set_request(about, decided=True)
        say(item, "customer", escalation.TELL_CLIENT.format(decision=ask["decision"]), at)
        return close(item, "resolved", at)
    if item.state.get("act_by"):  # the technician confirmed the task: was it done?
        return _owner_checks_task(shift, item, at)
    if item.nudges >= len(owner.NUDGES):
        say(item, "customer", owner.GIVES_UP, at)
        return close(item, "left" if item.first_reply_at else "missed", at)
    say(item, "customer", owner.NUDGES[item.nudges], at)
    item.nudges += 1
    item.next_nudge_at = at + timedelta(minutes=2) * WAIT[_mood(item)]


def _owner_checks_task(shift: Shift, item: WorkItem, at: datetime) -> None:
    target = _owner_target(shift, item)
    if target and target.first_reply_at and target.first_reply_at <= datetime.fromisoformat(item.state["act_by"]):
        keep(item, got=[*item.state["got"], "acted"])
        say(item, "customer", f"I see that you answered {owner.number(target)}. Thank you.", at)
        close(item, "resolved", at)
    elif at >= datetime.fromisoformat(item.state["act_by"]):
        say(item, "customer", f"You said you would do it, but {owner.number(target)} is still waiting. I am disappointed." if target else owner.NOT_SATISFIED, at)
        close(item, "ended", at)
    else:
        item.next_nudge_at = at + timedelta(seconds=5)


def _set_request(about: WorkItem, **values) -> None:
    keep(about, asks=[{**a, **values} if a["kind"] == "business" else a for a in about.state["asks"]])


def _escalation_step(shift: Shift, item: WorkItem, body: str, at: datetime) -> None:
    """One message of the technician in an escalation, and the answer."""
    about, first = _owner_target(shift, item), not any(m.sender == "staff" for m in item.messages)
    said = "\n".join([m.body for m in item.messages if m.sender == "staff"] + [body])
    say(item, "staff", body, at)
    r = escalation.judge(item.state["category"], about, said, first, item.state["tries"])
    keep(item, tries=item.state["tries"] + 1, points={**r["points"], "category": min(item.state["points"].get("category", 1), r["points"].get("category", 0))})
    say(item, "customer", (owner.RUDE if written.conduct(body) else "") + r["text"], at)
    if r.get("decide"):
        _set_request(about, decided=True)
    if r.get("to_management"):
        _set_request(about, to_management=True)
    if r["close"]:
        return close(item, r["close"], at)
    if r.get("later"):
        keep(item, decision_due=True)
        item.status, item.next_nudge_at = "answered", at + timedelta(seconds=random.randint(30, 75))
    else:
        item.status, item.next_nudge_at = "customer_reply", at + timedelta(minutes=2) * WAIT[_mood(item)]


def _owner_reply(shift: Shift, item: WorkItem, body: str, at: datetime) -> None:
    kind, target = item.state["topic"], _owner_target(shift, item)
    said = "\n".join([m.body for m in item.messages if m.sender == "staff"] + [body])
    say(item, "staff", body, at)
    item.first_reply_at = item.first_reply_at or at
    got = [k for k in owner.CHECKS[kind] if k in owner.check(kind, shift, target, said) or k in item.state["got"]]
    missing = [k for k in owner.CHECKS[kind] if k not in got and k != "acted"]
    keep(item, got=got, answers=item.state.get("answers", 0) + 1)
    tone = owner.RUDE if written.conduct(body) else ""
    if missing and item.state["answers"] < 3:
        say(item, "customer", tone + owner.MISSING[missing[0]], at)
        item.status, item.next_nudge_at = "customer_reply", at + timedelta(minutes=2) * WAIT[_mood(item)]
    elif missing:
        say(item, "customer", tone + owner.NOT_SATISFIED, at)
        close(item, "ended", at)
    elif "acted" in owner.CHECKS[kind]:
        say(item, "customer", tone + "Good. I'll check in a few minutes.", at)
        item.status, item.next_nudge_at = "answered", at + timedelta(seconds=5)
        keep(item, act_by=(at + timedelta(minutes=5)).isoformat())
    else:
        say(item, "customer", tone + random.choice(owner.SATISFIED), at)
        close(item, "resolved", at)


def _client_writes(item: WorkItem, at: datetime) -> None:
    """The client's answer to the technician's last reply: a repeated or new question, or thanks and goodbye."""
    asks, rounds = item.state["asks"], list(item.state["rounds"])
    again = [a for a in asks if a.get("again")]
    if item.state.get("solution_id") and (broken := _still_broken(object_session(item), item)) is not False:
        if broken:
            _cancel(item, followups.CANCEL_BROKEN, at)
        return  # still being checked: the client looks at it in a moment
    if item.state.get("info_due"):
        return _client_informs(item, at)
    if item.state.get("say_next"):  # a complaint about the wording, or they did not understand what is wanted
        body = item.state["say_next"]
        keep(item, say_next=None)
    elif again:
        body = random.choice(followups.AGAIN).format(q=again[0]["q"])
        keep(item, asks=[{**a, "again": False} for a in asks])
    elif rounds:
        said = "\n".join(m.body for m in item.messages if m.sender == "staff")
        body, new = dialogue.compose(item, rounds.pop(0), said, random)
        keep(item, asks=asks + new, rounds=rounds)
        if any(a["kind"] == "new" for a in new):  # another problem needs more time
            extra = timedelta(minutes=item.shift.config["ticket_resolve"] * 0.4)
            item.due_at = max(item.due_at, min(item.due_at + extra, item.shift.ends_at))
    elif proof.needed(item) and not proof.given(item):
        say(item, "customer", random.choice(followups.NO_PROOF), at)
        return close(item, "resolved", at)
    else:
        say(item, "customer", random.choice(followups.THANKS[_mood(item)]), at)
        return close(item, "resolved", at)
    keep(item, client_at=None, promise=None)
    say(item, "customer", body, at)
    item.status, item.next_nudge_at = "customer_reply", at + _chase_after(item)


def _client_informs(item: WorkItem, at: datetime) -> None:
    """The details the technician asked for, two at a time: the client has to look for the rest."""
    due, given = item.state["info_due"], item.state.get("info_given", [])
    now, rest = due[:2], due[2:]
    facts = {i["key"]: i["answer"] for i in item.content["info"]}
    start = followups.INFO_AGAIN if all(k in given for k in now) else random.choice(followups.INFO_START)
    say(item, "customer", "\n\n".join([start, *(facts[k] for k in now)] + ([followups.INFO_MORE] if rest else [])), at)
    keep(item, info_due=rest, info_given=[*given, *(k for k in now if k not in given)], promise=None, client_at=_soon(item, at, 15, 40) if rest or item.state.get("say_next") else None)
    item.status, item.next_nudge_at = "customer_reply", at + _chase_after(item)


def _asked_for_info(item: WorkItem, body: str, at: datetime, holding: bool) -> bool:
    """A ticket that began with too little information: does the client have to answer a question of the technician?"""
    info = item.content.get("info")
    if not info or item.state.get("solution_id"):
        return False
    keys, asked = dialogue.requested(info, body), item.state.get("info_asked", [])
    if keys:
        fresh = [k for k in keys if k not in asked]
        keep(item, info_asked=[*asked, *fresh], info_due=fresh or keys, client_at=_soon(item, at))
    elif "?" in body and not holding and item.state.get("unclear", 0) < 2 and not any(map(dialogue.is_open, item.state.get("asks", []))):
        keep(item, unclear=item.state.get("unclear", 0) + 1, say_next=random.choice(followups.INFO_UNCLEAR), client_at=_soon(item, at))
    else:
        return False
    return True


def _judge_style(item: WorkItem, body: str, at: datetime) -> dict:
    """Replies like from a chatbot, or too technical for this client: the client complains the first time, the owner hears of it."""
    faults = dialogue.style_faults(item, body)
    noted = item.state.get("wording", {})
    new = [k for k in faults if k not in noted]
    if faults:
        keep(item, wording={**noted, **{k: noted.get(k) or faults[k][:4] for k in faults}})
    if new:
        _owner_hears(item, at)
    return {k: faults[k] for k in new}


def _style_ask(kind: str) -> dict:
    return {"key": f"style:{kind}", "kind": "style", "style": kind, "q": random.choice(followups.STYLE[kind]),
            "expected": ["The same in your own words, about this case" if kind == "robotic" else "The same in simple words"]}


def _owner_hears(item: WorkItem, at: datetime) -> None:
    """The owner complains about the wording and raises it to management, who ask for an explanation themselves."""
    shift = item.shift
    if not shift.config["owner"]:
        return
    mine = [i for i in shift.items if i.kind == "owner" and i.state.get("topic") in ("wording", "management_wording")]
    if len(mine) >= 3 or any(i.state["target"] == item.id for i in mine):
        return
    plan = [("wording", owner.NAME, 45)] + ([("management_wording", escalation.MANAGEMENT, 300)] if not mine else [])
    for topic, name, seconds in plan:
        when = at + timedelta(seconds=seconds)
        if when < shift.ends_at:
            shift.items.append(WorkItem(kind="owner", content_key="owner", subject="Wording of a reply", department="Management", priority="high", customer_name=name,
                                        content={}, state={"topic": topic, "target": item.id}, status="scheduled", arrives_at=when,
                                        reply_due_at=when + timedelta(seconds=shift.config["owner_reply"]), due_at=min(when + timedelta(minutes=10), shift.ends_at)))


def _expect_client(item: WorkItem, at: datetime, body: str, holding: bool) -> None:
    """After a reply to the client: which questions it answered, and whether the client writes back soon."""
    new = _judge_style(item, body, at)
    asks, again = dialogue.answer(item.state.get("asks", []), body, holding, item.state.get("wording") and dialogue.style_faults(item, body), proof.given(item))
    keys = {a["key"] for a in again}
    keep(item, asks=[{**a, "again": True} if a["key"] in keys else a for a in asks])
    doubts = [_style_ask(next(iter(new)))] if new else []
    if item.state.get("solution_id") and proof.needed(item) and not proof.given(item) and not any(a["kind"] == "proof" for a in asks):
        doubts.append({"key": "proof", "kind": "proof", "q": random.choice(followups.PROOF_WANTED), "expected": ["Console output or a test result that shows it works"]})
    if doubts:
        keep(item, asks=[*item.state["asks"], *doubts], say_next="\n\n".join(d["q"] for d in doubts), client_at=_soon(item, at))
        item.next_nudge_at = None
        _asked_for_info(item, body, at, holding)
        return
    if _asked_for_info(item, body, at, holding):
        return
    waiting = any(dialogue.is_open(a) for a in asks) and not again
    rounds = item.state.get("rounds", [])
    solved = bool(item.state.get("solution_id"))
    if again or (not waiting and (solved or (rounds and rounds[0] != "doubt"))):  # doubts come after the solution only
        keep(item, client_at=_soon(item, at))
        if solved and not again:
            item.next_nudge_at = None  # it is the client's turn


def _chat_silence(item: WorkItem, at: datetime) -> None:
    silent = item.state.get("silent", 0) + 1
    item.nudges += 1
    keep(item, silent=silent)
    if item.status == "ringing":
        if at - item.arrives_at >= max(CHAT_MISSED * _patience(item), 2 * (item.reply_due_at - item.arrives_at)):
            say(item, "customer", "Nobody is answering, so I'll try somewhere else.", at)
            return close(item, "missed", at)
        say(item, "customer", CHAT_RINGING[min(silent, len(CHAT_RINGING)) - 1], at)
    elif silent > len(CHAT_SILENT):
        say(item, "customer", chat_rules.PATIENCE_MESSAGES[5], at)
        keep(item, status="abandoned")
        return close(item, "left", at)
    else:
        promise = item.state.get("promise")
        say(item, "customer", BROKEN_PROMISE[0].format(m=promise) if promise else CHAT_SILENT[silent - 1], at)
        keep(item, promise=None)
    item.next_nudge_at = at + CHAT_SILENCE * _patience(item)


def _chat_patience(item: WorkItem, at: datetime) -> None:
    state = {**item.state}
    if state.get("promise"):
        return  # they agreed to wait
    before = state["stage"]
    text = chat_engine.tick(item.content, state, item.first_reply_at, at)
    if state["stage"] != before:
        item.state = state
    if text:
        say(item, "customer", text, at)
        if state["status"] == "abandoned":
            close(item, "left", at)


def _sync_lab(db: Session, shift: Shift, item: WorkItem, at: datetime) -> None:
    """Follows the Docker server of a ticket or alert while the item is open."""
    a = db.get(TrainingAttempt, item.attempt_id) if item.attempt_id else None
    if not a or item.status == "closed":
        return
    if a.status == "ready":
        if shift.last_seen_at and shift.last_seen_at > (a.last_seen_at or a.started_at):
            a.last_seen_at = shift.last_seen_at  # working on another ticket is not leaving the server alone
        if a.deadline_at and a.deadline_at > shift.ends_at:
            a.deadline_at = shift.ends_at
        if not item.state.get("ready"):  # the wait for a free slot and the preparation do not count against the technician
            asked = datetime.fromisoformat(item.state["lab_requested"])
            item.due_at = min(item.due_at + max(at - asked, timedelta(0)), shift.ends_at)
            keep(item, ready=True)
            say(item, "system", "The server is ready.", at)
    elif a.status in ENDED and not item.state.get("lab_over"):
        keep(item, lab_over=True)
        if a.status in ("failed", "terminated"):
            say(item, "system", "The server could not be used. This item does not count.", at)
            close(item, "lab_failed", at)
        else:
            why = "was closed because nobody was working on it" if a.status == "abandoned" else "reached its time limit and was checked as it stood"
            say(item, "system", f"The server {why}. Finish with your closing message.", at)


# --- ending ---

def _finish(shift: Shift, at: datetime, reason: str, after: list[Callable]) -> None:
    for item in list(shift.items):
        if item.status == "scheduled":
            shift.items.remove(item)  # it never arrived
        elif item.status != "closed":
            solved = item.state.get("solution_id")
            close(item, "missed" if item.first_reply_at is None else "resolved" if solved else "expired", at)
            if item.attempt_id:
                after.append(lambda aid=item.attempt_id: stop_lab(aid, "timed_out", "the shift ended: graded as it stood"))
    shift.status, shift.ended_at, shift.end_reason = "grading", at, reason


def stop_lab(attempt_id: int, status: str, reason: str) -> None:
    """Grades a running lab; one that was not ready yet is cancelled."""
    from ...db import SessionLocal
    from .. import grading
    from ..lifecycle import end_attempt
    if grading.begin(attempt_id, status, reason):
        return
    with SessionLocal() as db:
        a = db.get(TrainingAttempt, attempt_id)
        if a and a.status in ("queued", "provisioning"):
            end_attempt(db, a, "abandoned", reason)


def _settle(db: Session, shift: Shift, at: datetime) -> None:
    """Scores what is closed and graded; completes the shift once nothing is left to grade."""
    waiting = False
    for item in shift.items:
        if item.status != "closed" or item.score is not None or item.outcome == "lab_failed":
            continue
        a = db.get(TrainingAttempt, item.attempt_id) if item.attempt_id else None
        if a and a.status not in ENDED:
            waiting = True
        elif a and a.status == "failed":
            item.outcome = "lab_failed"  # preparing or grading broke: not the technician's fault
        else:
            if item.outcome == "resolved" and _still_broken(db, item):
                _cancel(item, followups.CANCEL_BROKEN, at)
            db.flush()
            scoring.score_item(item)
    if shift.status == "grading" and not waiting:
        scoring.score_shift(shift)
        shift.status = "completed"


# --- what the technician does ---

def start(db: Session, user: User, name: str, config: dict, rng: random.Random | None = None, at: datetime | None = None) -> Shift:
    db.scalar(select(User).where(User.id == user.id).with_for_update())  # two clicks cannot start two shifts
    if db.scalar(select(Shift.id).where(Shift.user_id == user.id, Shift.status == "active")):
        raise HTTPException(409, "you already have a running shift")
    if db.scalar(select(TrainingAttempt.id).where(TrainingAttempt.user_id == user.id, TrainingAttempt.status.in_((*ACTIVE, "queued")))):
        raise HTTPException(409, "finish or abandon your unfinished test first")
    at = at or clock()
    shift = Shift(user_id=user.id, profile_name=name, config=config, started_at=at, ends_at=at + timedelta(minutes=config["minutes"]), last_seen_at=at)
    shift.items = planner.build(db, user, shift, config, rng or random.Random())
    if not shift.items:
        raise HTTPException(409, "there is no work for this mode: its server scenarios are missing or disabled")
    db.add(shift)
    db.commit()
    return advance(db, shift.id, at)


def _open_item(db: Session, shift_id: int, item_id: int) -> WorkItem:
    shift = lock(db, shift_id)
    item = next((i for i in shift.items if i.id == item_id and i.status != "scheduled"), None) if shift else None
    if not item:
        raise HTTPException(404, "no such item")
    if shift.status != "active" or item.status == "closed":
        raise HTTPException(409, "this is already closed")
    return item


def accept(db: Session, shift_id: int, item_id: int) -> None:
    """Picks up a chat or acknowledges an alert."""
    item, at = _open_item(db, shift_id, item_id), clock()
    if item.status == "ringing" and item.kind == "server":
        item.status, item.next_nudge_at = "customer_reply", at + _chase_after(item)
    elif item.status == "ringing":
        item.status, item.next_nudge_at = "active", at + CHAT_SILENCE * _patience(item)
        keep(item, silent=0)
    elif item.status == "firing":
        item.status, item.next_nudge_at = "acknowledged", None
        say(item, "system", "Acknowledged.", at)
    else:
        raise HTTPException(409, "already picked up")
    item.first_reply_at, item.unread = at, False
    db.commit()


def _attach(item: WorkItem, output: str, at: datetime) -> None:
    if output.strip() and item.kind in ("steps", "server"):
        say(item, "proof", output.strip()[:4000], at)


def reply(db: Session, shift_id: int, item_id: int, body: str, internal: bool = False, output: str = "") -> None:
    item, at = _open_item(db, shift_id, item_id), clock()
    if internal or item.kind == "alert":
        if item.kind in ("chat", "owner"):
            raise HTTPException(409, "chats have no internal notes")
        say(item, "note", body, at)
        db.commit()
        return
    if item.kind == "chat":
        _chat_reply(item, body, at)
    elif item.kind == "owner":
        (_escalation_step if item.state.get("by_tech") else _owner_reply)(item.shift, item, body, at)
    else:
        if item.status == "ringing":
            raise HTTPException(409, "accept the chat first")
        if len(body.split()) < 3 and not is_chat(item):
            raise HTTPException(422, "write a real update for the client")
        say(item, "staff", body, at)
        db.flush()  # the attachment comes after the message
        _attach(item, output, at)
        minutes = promised_minutes(body)
        _answered(item, at, minutes, cap=20)
        item.status = "answered"
        if item.state.get("solution_id"):
            keep(item, solved_at=at.isoformat())
        _expect_client(item, at, body, holding=minutes is not None)
    item.unread = item.kind in ("chat", "owner") and item.status == "closed"
    db.commit()


def _answered(item: WorkItem, at: datetime, minutes: int | None, cap: int) -> None:
    item.first_reply_at = item.first_reply_at or at
    holds = item.state.get("holds", 0) + (minutes is not None)
    minutes = min(minutes, cap) if minutes and holds <= 3 else None  # a client waits on request three times, not forever
    keep(item, promise=minutes, holds=holds, silent=0)
    usual = _chase_after(item)
    item.next_nudge_at = at + (timedelta(minutes=minutes) if minutes else usual)


def _chat_reply(item: WorkItem, body: str, at: datetime) -> None:
    if item.status == "ringing":
        raise HTTPException(409, "accept the chat first")
    minutes = promised_minutes(body)
    say(item, "staff", body, at)
    state = {**item.state, "events": list(item.state["events"]), "sent": list(item.state["sent"]), "asked": list(item.state["asked"])}
    answer = chat_engine.reply(item.content, state, body, item.first_reply_at, at, hold=minutes is not None)
    item.state = state
    _answered(item, at, minutes, cap=8)
    new = _judge_style(item, body, at)
    say(item, "customer", answer, at)
    if new and state["status"] == "active":
        say(item, "customer", random.choice(followups.STYLE[next(iter(new))]), at)
    if state["status"] == "completed":
        close(item, "resolved", at)
    elif state["status"] == "abandoned":
        close(item, "left", at)


def escalate(db: Session, shift_id: int, item_id: int, category: str, body: str) -> None:
    """The technician opens a chat with the owner or management about a ticket or chat."""
    shift, at = lock(db, shift_id), clock()
    about = next((i for i in shift.items if i.id == item_id and i.status != "scheduled" and i.kind != "owner"), None)
    if shift.status != "active":
        raise HTTPException(409, "the shift is over")
    if not about or category not in escalation.CATEGORIES:
        raise HTTPException(422, "choose what the escalation is about")
    if any(i.state.get("by_tech") and i.status != "closed" and i.state["target"] == about.id for i in shift.items):
        raise HTTPException(409, "you already have an open escalation about this")
    name = escalation.MANAGEMENT if category == "management" else owner.NAME
    item = WorkItem(kind="owner", content_key="escalation", subject=f"{escalation.CATEGORIES[category]} escalation about {owner.number(about)}",
                    department="Management", priority="high", customer_name=name, content={}, status="answered", arrives_at=at, reply_due_at=at,
                    due_at=shift.ends_at, first_reply_at=at,
                    state={"by_tech": True, "topic": "escalation", "category": category, "target": about.id, "tries": 0, "points": {}})
    shift.items.append(item)
    _escalation_step(shift, item, body, at)
    db.commit()


def resolve(db: Session, shift_id: int, item_id: int, body: str, output: str = "") -> None:
    """Finishes an item: a ticket with the solution (the client may still ask back), an alert with a note, a chat as it stands."""
    item, at = _open_item(db, shift_id, item_id), clock()
    attempt_id = None
    if item.kind == "owner":
        raise HTTPException(409, "the owner ends this chat, not you")
    if item.kind == "chat":
        if item.status == "ringing":
            raise HTTPException(409, "accept the chat first")
        close(item, "ended", at)
    else:
        if len(body.split()) < 3:
            raise HTTPException(422, "write what was done before closing" if item.kind == "alert" else "write the final reply to the client before closing")
        if item.kind in LAB_KINDS:
            a = db.get(TrainingAttempt, item.attempt_id) if item.attempt_id else None
            if not a or a.status in ("queued", "provisioning"):
                raise HTTPException(409, "open the server and repair it before closing")
            attempt_id = a.id if a.status == "ready" else None
        if item.status == "ringing":
            raise HTTPException(409, "accept the chat first")
        say(item, "note" if item.kind == "alert" else "staff", body, at)
        message = item.messages[-1]
        db.flush()  # the message gets its id, and the attachment comes after it
        _attach(item, output, at)
        if item.kind == "steps" and dialogue.missing(item) and not item.state.get("premature"):  # a guess: the client gave no details yet
            _answered(item, at, None, cap=20)
            keep(item, premature=True, say_next=followups.INFO_MISSING, client_at=_soon(item, at))
            item.status = "answered"
            _judge_style(item, body, at)
        elif item.kind != "alert" and (item.state.get("rounds") or dialogue.style_faults(item, body) or (proof.needed(item) and not proof.given(item)) or any(map(dialogue.is_open, item.state.get("asks", [])))):
            _answered(item, at, None, cap=20)
            item.status = "answered"
            keep(item, solution_id=item.state.get("solution_id") or message.id, solved_at=at.isoformat())
            _expect_client(item, at, body, holding=False)
        else:
            item.first_reply_at = item.first_reply_at or at
            close(item, "resolved", at)
    db.commit()
    if attempt_id:
        stop_lab(attempt_id, "completed", "completed by the technician")
    advance(db, shift_id)


def open_server(db: Session, shift_id: int, item_id: int) -> None:
    """Asks for the Docker server of a ticket or alert (it may have to wait for a free slot)."""
    item, at = _open_item(db, shift_id, item_id), clock()
    if item.kind not in LAB_KINDS:
        raise HTTPException(409, "this item has no server")
    if item.attempt_id:
        raise HTTPException(409, "the server was already opened")
    if item.status == "firing":
        raise HTTPException(409, "acknowledge the alert first")
    if item.status == "ringing":
        raise HTTPException(409, "accept the chat first")
    allowed = item.shift.config["servers_at_once"]
    running = db.scalars(select(TrainingAttempt).where(TrainingAttempt.user_id == item.shift.user_id,
                                                       TrainingAttempt.status.in_((*ACTIVE, "queued")))).all()
    if len(running) >= allowed:
        raise HTTPException(409, "close the server you are working on first" if allowed == 1 else f"you can run {allowed} servers at once; close one first")
    sc = db.get(Scenario, item.scenario_id) if item.scenario_id else None
    if not sc or not sc.current_version_id or sc.resource_weight > settings_store.get_all(db)["max_resource_weight"]:
        say(item, "system", "This server is not available any more. The item does not count.", at)
        close(item, "lab_failed", at)
        db.commit()
        return
    a = TrainingAttempt(user_id=item.shift.user_id, scenario_id=sc.id, scenario_version_id=sc.current_version_id, scenario_name=sc.name,
                        resource_weight=sc.resource_weight, status="queued")
    db.add(a)
    db.flush()
    item.attempt_id = a.id
    keep(item, lab_requested=at.isoformat())
    db.commit()
    scheduler.kick()


def record_typing(db: Session, item_id: int, chars: int, ms: int) -> None:
    db.expire_all()
    item = db.scalar(select(WorkItem).where(WorkItem.id == item_id))
    shift = lock(db, item.shift_id)
    if shift.status != "completed":  # with the last message of a shift the result is already written
        skills.record(item, chars, ms)
        db.commit()


def mark_read(db: Session, shift_id: int, item_id: int) -> None:
    shift = lock(db, shift_id)
    for i in shift.items:
        if i.id == item_id:
            i.unread = False
    db.commit()


def end(db: Session, shift_id: int, reason: str) -> Shift:
    shift, after = lock(db, shift_id), []
    if shift.status != "active":
        raise HTTPException(409, "the shift is already over")
    _finish(shift, clock(), reason, after)
    db.commit()
    for f in after:
        f()
    return advance(db, shift_id)
