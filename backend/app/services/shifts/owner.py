"""The owner of the hosting company, who writes in the chat while the technician is busy: complains about a neglected
ticket or a bad rating, asks for an explanation, or gives a task. What they write is about the real state of the shift
at that moment, and so is what counts as a good answer."""
import random
import re

from ...models import Shift, WorkItem
from .dialogue import CAUSE

NAME = "Raymond Cole, owner"
TICKETS = ("steps", "server")
PREFIX = {"steps": "T", "server": "T", "chat": "C", "alert": "A", "owner": "O"}

ASKS = {
    "neglected": ["I just looked at {no} from {client}. They are still waiting for us. Why is nobody taking care of it, and what happens now?",
                  "{client} complained to me directly about {no}. Explain to me why this ticket is lying around and what you are going to do about it."],
    "delay": ["I went through the queue: {late} of {all} clients and alerts got their first answer too late today. Why are we so slow, and what are you going to change?",
              "We are too slow today, {late} of {all} first responses came late. Explain that to me, and tell me what happens now."],
    "rating": ["{client} gave us {stars} of 5 for {no} and wrote: \"{comment}\" What went wrong there, and how do we do better?",
               "I see a bad rating from {client} on {no}. Please explain what happened and what you will do differently."],
    "priority": ["Please take {no} from {client} next. It is an important customer and I promised them a quick answer. Confirm that you do it.",
                 "I need you to do something for me: answer {client} on {no} now, before anything else. Tell me when you are on it."],
    "alert": ["I got a monitoring mail about {host}. What is broken there, and when will it be fixed?",
              "{host} is red on my screen. Do our customers notice it? Tell me what you know and how long it will take."],
    "wording": ["{client} complained about your answer in {no}: it {fault}. We do not write to our clients like that. Why did you send it, and what will you do differently? "
                "I have raised this to management as well.",
                "I just read {no}. Your answer to {client} {fault}. That is not our support, and I have raised it to management. Explain it to me, and tell me what you change."],
    "management_wording": ["Raymond raised a complaint about your answer to {client} in {no}, because it {fault}. Please explain in writing why this happened and what you will do so that it does not happen again."],
    "summary": ["Quick question for my meeting: how many tickets are open right now, and which one are you working on?",
                "Give me a short status, please. How many open tickets do we have and what comes first?"],
    "wrapup": ["How did it go so far? How many tickets did you solve, and is there anything I should know?"],
}
OPENING = {"calm": "Hi, it's Raymond.", "normal": "Raymond here.", "tense": "Raymond here. I'm not happy with what I'm seeing today.",
           "furious": "This is Raymond, and I am really angry right now!"}
CHECKS = {  # what a good answer contains
    "neglected": ["ref", "reason", "plan"], "rating": ["reason", "plan"], "wording": ["reason", "plan"], "management_wording": ["reason", "plan"], "delay": ["reason", "plan"], "priority": ["confirm", "acted"],
    "alert": ["ref", "time"], "summary": ["count", "ref"], "wrapup": ["count"],
}
LABELS = {"ref": "Says which ticket or server it is about", "reason": "Explains the reason", "plan": "Says what happens next", "time": "Gives a time",
          "count": "Gives the right number", "confirm": "Confirms the task", "acted": "Did the task in time"}
MISSING = {"ref": "Which one exactly?", "reason": "Why did this happen?", "plan": "What are you going to do now?", "time": "How long will it take?",
           "count": "That number doesn't match what I see. How many exactly?", "confirm": "Will you do it, yes or no?"}
NUDGES = ["Hello? I asked you something.", "I'm still waiting for your answer.", "I can see that you are online. Answer me, please."]
FAULTS = {"robotic": "reads like it was copied from ChatGPT", "technical": "is so technical that no client understands it"}
GIVES_UP = "Fine. If nobody answers me, we will talk about it tomorrow."
SATISFIED = ["Good, that's what I wanted to hear. Go on.", "All right, thank you. Keep me posted.", "OK, understood. Thanks."]
NOT_SATISFIED = "That is not good enough, but I have to go into a meeting. We will talk about it later."
RUDE = "Watch your tone. "

PLAN = re.compile(r"\b(i will|i'll|we will|we'll|i am|i'm|going to|next|right now|already|from now on|next time|first)\b", re.I)
TIME = re.compile(r"\b(\d+\s*(?:min|minutes?|hours?|h)\b|half an hour|an hour|few minutes|by \d)", re.I)
CONFIRM = re.compile(r"\b(yes|sure|ok|okay|of course|will do|on it|right away|i will|i'll|doing it|taking it|done|understood|certainly|i am|i'm)\b", re.I)
WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def number(i: WorkItem) -> str:
    return f"{'C' if i.content.get('channel') == 'chat' else PREFIX[i.kind]}-{10000 + i.id}"


def open_tickets(shift: Shift) -> int:
    return sum(i.kind in TICKETS and i.status not in ("scheduled", "closed") for i in shift.items)


def solved_tickets(shift: Shift) -> int:
    return sum(i.kind in TICKETS and i.outcome == "resolved" for i in shift.items)


def topic(shift: Shift, item: WorkItem, at, rng: random.Random) -> tuple[str, WorkItem | None]:
    """What the owner has noticed: neglect first, then bad ratings, alerts, and errands of their own."""
    done = {(o.state.get("topic"), o.state.get("target")) for o in shift.items if o.kind == "owner" and o is not item}
    live = [i for i in shift.items if i.kind != "owner" and i.status not in ("scheduled", "closed")]
    found: list[list[tuple[str, WorkItem | None]]] = [
        [("neglected", i) for i in live if i.kind in TICKETS and i.status in ("open", "customer_reply") and (i.nudges or at > i.reply_due_at)],
        [("delay", None)] if _slow(shift) else [],
        [("rating", i) for i in shift.items if i.status == "closed" and i.kind != "owner" and ((i.result or {}).get("rating") or {}).get("stars", 5) <= 2],
        [("priority", i) for i in live if i.kind in TICKETS and not i.first_reply_at] + [("alert", i) for i in live if i.kind == "alert"],
        [("summary", None)] if open_tickets(shift) else [("wrapup", None)],
    ]
    for group in found:
        group = [(t, i) for t, i in group if (t, i.id if i else None) not in done]
        if group:
            return rng.choice(group)
    return ("summary" if open_tickets(shift) else "wrapup"), None


def _slow(shift: Shift) -> bool:
    from .reviews import DELAY_MIN, DELAY_SHARE, late
    slow, n = late(shift.items)
    return slow >= DELAY_MIN and slow / n >= DELAY_SHARE


def opening(kind: str, target: WorkItem | None, mood: str, rng: random.Random, slow: tuple[int, int] = (0, 0)) -> str:
    values = {"late": slow[0], "all": slow[1]}
    if target:
        rating = (target.result or {}).get("rating") or {}
        values |= {"no": number(target), "client": target.customer_name, "host": target.content.get("host", ""), "stars": rating.get("stars"), "comment": rating.get("comment"),
                   "fault": " and ".join(FAULTS[k] for k in FAULTS if k in target.state.get("wording", {}))}
    if kind == "management_wording":
        return "This is the management office. " + rng.choice(ASKS[kind]).format(**values)
    return f"{OPENING[mood]} {rng.choice(ASKS[kind]).format(**values)}"


def check(kind: str, shift: Shift, target: WorkItem | None, text: str) -> set[str]:
    """The parts of a good answer that a reply contains ("acted" is seen later, by what the technician does)."""
    low, got = text.lower(), set()
    refs = [target] if target else [i for i in shift.items if i.kind in (*TICKETS, "alert") and i.status not in ("scheduled", "closed")]
    for i in refs:
        names = [number(i), str(10000 + i.id), i.customer_name.split(" ")[0] if i.customer_name else "", i.content.get("host", "")]
        if any(n and n.lower() in low for n in names) or (len(i.subject) > 5 and i.subject.lower() in low):
            got.add("ref")
    if target and target.kind in TICKETS and re.search(r"\b(this|the|that|their) (ticket|client|customer)\b", low):
        got.add("ref")
    n = solved_tickets(shift) if kind == "wrapup" else open_tickets(shift)
    plain = re.sub(r"\b[a-z]-\d+|\d{4,}|\d+\s*min\w*", " ", low)
    if re.search(rf"\b{n}\b", plain) or (n < len(WORDS) and re.search(rf"\b{WORDS[n]}\b", plain)) or (n == 0 and re.search(r"\bnone\b", plain)):
        got.add("count")
    if len(text.split()) >= 6 and (CAUSE.search(text) or re.search(r"\b(busy|other (?:tickets?|clients?|chats?|alerts?)|priority|urgent|at the same time|sorry)\b", low)):
        got.add("reason")
    got |= {k for k, rx in (("plan", PLAN), ("time", TIME), ("confirm", CONFIRM)) if rx.search(text)}
    return got & set(CHECKS[kind])
