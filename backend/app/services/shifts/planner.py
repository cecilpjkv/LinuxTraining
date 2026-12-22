"""What a new shift brings: picks the tickets, chats and alerts for a profile and spreads their arrival."""
import json
import random
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...content.alerts import ALERTS
from ...content.chats import SCENARIOS as CHATS
from ...content.characters import BY_MOOD, UPSET as UPSET_CHARACTERS
from ...models import Scenario, Shift, User, WorkItem
from ...content.business import BUSINESS
from ...content.followups import LONG_OPENING
from .. import chat_engine, settings_store
from . import dialogue, owner

LEVELS = {  # profile level -> difficulties of each source
    "steps": {"easy": ("easy",), "mixed": ("easy", "medium", "hard"), "hard": ("hard", "expert")},
    "server": {"easy": ("easy",), "mixed": ("easy", "intermediate"), "hard": ("intermediate", "advanced", "extra-hard")},
    "chat": {"easy": ("Beginner",), "mixed": ("Beginner", "Intermediate", "Senior"), "hard": ("Senior",)},
}
LEVELS["alert"] = LEVELS["server"]
REPLY_FACTOR = {"urgent": 0.5, "high": 0.75, "medium": 1.0, "low": 1.25}  # of the mode's first response time
UPSET = {"angry", "extremely_angry", "agitated", "demanding", "all_caps", "blaming_company"}
PHASE = {"steps": 0.0, "server": 0.1, "chat": 0.3, "alert": 0.45}  # so that the kinds do not all arrive together
DEPARTMENTS = {"Email": "Email support", "DNS": "Domains & DNS", "Security": "Security & abuse"}
NAMES = ["Priya Nair", "Tom Becker", "Amara Okafor", "Luis Ortega", "Hannah Weiss", "Kenji Mori", "Sofia Rossi", "Daniel Cho",
         "Leila Haddad", "Marek Dvorak", "Grace Mensah", "Oliver Grant", "Ines Duarte", "Ravi Menon", "Chloe Martin", "Anton Berg"]


@lru_cache
def cases() -> list[dict]:
    folder = Path(__file__).resolve().parents[2] / "content" / "cases"
    return [c for f in sorted(folder.glob("*.json")) for c in json.loads(f.read_text(encoding="utf-8"))["cases"]]


def case_priority(case: dict) -> str:
    p = set(case["personality"])
    if p & {"business_critical", "extremely_angry"}:
        return "urgent"
    if p & {"angry", "agitated", "demanding", "all_caps", "blaming_company"} or case["difficulty"] in ("hard", "expert"):
        return "high"
    return "low" if case["difficulty"] == "easy" and p <= {"calm", "normal", "non_technical", "confused"} else "medium"


MOOD_PERSONALITY = {"tense": "agitated", "furious": "extremely_angry"}
MOOD_OPENING = {
    "tense": ["I have been waiting for help with this and I am losing patience.", "This needs to be fixed soon, it is causing real trouble here.",
              "I contacted you before and nobody solved it."],
    "furious": ["This is the third time I have to contact you about this!", "This is completely unacceptable, I am paying for a service that does not work!",
                "I am extremely angry. Nobody at your company seems to care."],
}


def upset_case(case: dict, mood: str, rng: random.Random) -> dict:
    """The case as this client tells it; the tone checks of the scoring follow the personality."""
    if mood not in MOOD_PERSONALITY:
        return case
    extra = MOOD_PERSONALITY[mood]
    return {**case, "personality": [p for p in case["personality"] if p not in ("calm", "normal", extra)] + [extra],
            "customer_message": f"{rng.choice(MOOD_OPENING[mood])} {case['customer_message']}"}


def talkative(content: dict, cfg: dict, level: str, extras: list[dict], rng: random.Random) -> tuple[dict, dict]:
    """The ticket's content and state for a client who writes back: planned follow-ups, a second problem for some of
    them, and now and then a long first message."""
    if level != "easy" and rng.random() < 0.4:
        content = {**content, "customer_message": rng.choice(LONG_OPENING).format(msg=content["customer_message"])}
    rounds = dialogue.plan(rng, cfg["ticket_questions"], level)
    if {"new", "long"} & set(rounds) and extras:
        other = extras.pop()
        content = {**content, "extra_case": {k: other[k] for k in ("title", "customer_message", "resolution_points")}}
    return content, {"rounds": rounds, "asks": []}


def upset_chat(chat: dict, mood: str, rng: random.Random) -> dict:
    """The chat's facts with the client's starting mood; an upset one also gives up sooner."""
    facts = {**chat["facts"], "initial_message": chat["initial_message"], "difficulty": chat["difficulty"]}
    if mood == "normal":
        return facts
    facts["initial_emotion"] = {"calm": "calm and cooperative", "tense": "impatient", "furious": "angry"}[mood]
    if mood in MOOD_OPENING:
        facts["initial_message"] = f"{rng.choice(MOOD_OPENING[mood])} {chat['initial_message']}"
        facts["abandonment_threshold"] = round(facts.get("abandonment_threshold", 15) * (0.85 if mood == "tense" else 0.7))
    return facts


def choose(rng: random.Random, pool: list, n: int, key, seen: set[str], used: set[str]) -> list:
    """n different ones, those the technician has never had first."""
    pool = [p for p in pool if key(p) not in used]
    rng.shuffle(pool)
    pool.sort(key=lambda p: key(p) in seen)
    used.update(key(p) for p in pool[:n])
    return pool[:n]


def build(db: Session, user: User, shift: Shift, cfg: dict, rng: random.Random) -> list[WorkItem]:
    start, length = shift.started_at, timedelta(minutes=cfg["minutes"])
    rows = db.execute(select(WorkItem.content_key).join(Shift).where(Shift.user_id == user.id)).scalars()
    seen, used = set(rows), set()
    names = rng.sample(NAMES, len(NAMES))

    def arrivals(kind: str, n: int) -> list[datetime]:
        window = length * cfg["arrival_percent"] / 100
        return [start + window * ((i + PHASE[kind]) / n) + timedelta(seconds=rng.randint(0, 60)) for i in range(n)]

    items: list[WorkItem] = []

    def level(kind):
        return LEVELS[kind][cfg[f"{kind}_level"]]

    # labs first: alerts have the smaller pool. A repair must fit into the time left when it arrives.
    max_weight = settings_store.get_all(db)["max_resource_weight"]
    labs = [s for s in db.scalars(select(Scenario).where(Scenario.enabled.is_(True), Scenario.current_version_id.is_not(None),
                                                         Scenario.resource_weight <= max_weight))]
    for kind in ("alert", "server"):
        pool = [s for s in labs if s.difficulty in level(kind) and (kind == "server" or s.slug in ALERTS)]
        for at in arrivals(kind, cfg[kind]):
            left = (shift.ends_at - at) / timedelta(minutes=1)
            fit = [s for s in pool if s.time_limit <= left] or [s for s in pool if s.time_limit <= cfg["minutes"]]
            for sc in choose(rng, fit, 1, lambda s: f"lab:{s.slug}", seen, used):
                items.append(_lab_item(kind, sc, at, names[len(items) % len(names)], cfg, rng))
    mood = cfg["ticket_mood"]
    pool = [c for c in cases() if c["difficulty"] in level("steps") and (mood != "calm" or not UPSET & set(c["personality"]))]
    chosen = choose(rng, pool, cfg["steps"], lambda c: f"case:{c['title']}", seen, used)
    chosen_titles = {c["title"] for c in chosen}
    extras = [c for c in cases() if c["difficulty"] == "easy" and c["title"] not in chosen_titles]  # second problems
    rng.shuffle(extras)
    for i in items:
        if i.kind == "server":
            i.content, i.state = talkative(i.content, cfg, cfg["server_level"], extras, rng)
    for at, case in zip(arrivals("steps", cfg["steps"]), chosen):
        case = upset_case(case, mood, rng)
        pr = case_priority(case)
        case, state = talkative(case, cfg, cfg["steps_level"], extras, rng)
        items.append(WorkItem(
            kind="steps", content_key=f"case:{case['title']}", subject=case["title"], priority=pr, content=case, state=state,
            department=DEPARTMENTS.get(case["category"], "Technical support"), customer_name=case["customer_name"], arrives_at=at,
            reply_due_at=at + timedelta(minutes=cfg["ticket_reply"] * REPLY_FACTOR[pr]), due_at=at + timedelta(minutes=cfg["ticket_resolve"])))
    pool = [c for c in CHATS if c["difficulty"] in level("chat")]
    for at, chat in zip(arrivals("chat", cfg["chat"]), choose(rng, pool, cfg["chat"], lambda c: f"chat:{c['scenario_id']}", seen, used)):
        facts = upset_chat(chat, cfg["chat_mood"], rng)
        items.append(WorkItem(
            kind="chat", content_key=f"chat:{chat['scenario_id']}", subject=chat["title"], department="Live chat", priority="urgent",
            customer_name=names[len(items) % len(names)], content=facts, state=chat_engine.new_state(facts),
            arrives_at=at, reply_due_at=at + timedelta(seconds=cfg["chat_reply"]), due_at=at + timedelta(minutes=cfg["chat_resolve"])))
    tickets = [i for i in items if i.kind in ("steps", "server")]
    rng.shuffle(tickets)
    for i, request in zip(tickets[:cfg["business"]], rng.sample(BUSINESS, len(BUSINESS))):
        i.content = {**i.content, "business": request}
        rounds = list(i.state["rounds"])
        rounds.insert(rng.randint(0, len(rounds)), "business")
        i.state = {**i.state, "rounds": rounds}
    for i in items:
        if i.kind != "alert":
            who = cfg["client_character"]
            if who == "mixed":
                angry = i.kind == "steps" and UPSET & set(i.content["personality"])
                who = rng.choice(UPSET_CHARACTERS if angry else BY_MOOD[cfg["chat_mood" if i.kind == "chat" else "ticket_mood"]])
            i.content = {**i.content, "character": who}
    for n in range(cfg["owner"] if items else 0):  # over the whole shift, not only while work arrives: there must be something to talk about
        at = start + length * (0.12 + 0.7 * (n + rng.random() * 0.6) / cfg["owner"])
        items.append(WorkItem(kind="owner", content_key="owner", subject="The owner", department="Management", priority="high", customer_name=owner.NAME,
                              content={}, state={}, arrives_at=at, reply_due_at=at + timedelta(seconds=cfg["owner_reply"]), due_at=at + timedelta(minutes=10)))
    if items:  # there is always something to do from the first second
        first = min(items, key=lambda i: i.arrives_at)
        shift_by = first.arrives_at - start
        first.arrives_at, first.reply_due_at, first.due_at = start, first.reply_due_at - shift_by, first.due_at - shift_by
    for i in items:
        i.due_at = min(i.due_at, shift.ends_at)
    return items


def _lab_item(kind: str, sc: Scenario, at: datetime, name: str, cfg: dict, rng: random.Random) -> WorkItem:
    content = {"description": sc.description, "difficulty": sc.difficulty, "category": sc.category, "time_limit": sc.time_limit}
    if kind == "alert":
        host, check, severity, output = ALERTS[sc.slug]
        return WorkItem(kind="alert", content_key=f"lab:{sc.slug}", scenario_id=sc.id, subject=f"{host}: {check}", department="Monitoring",
                        priority="urgent" if severity == "critical" else "high",
                        content={**content, "host": host, "check": check, "severity": severity, "output": output, "name": sc.name},
                        arrives_at=at, reply_due_at=at + timedelta(minutes=cfg["alert_reply"]), due_at=at + timedelta(minutes=cfg["alert_resolve"]))
    mood = cfg["ticket_mood"]
    pr = "urgent" if mood == "furious" else "medium" if sc.difficulty == "easy" and mood != "tense" else "high"
    opening = f"{rng.choice(MOOD_OPENING[mood])}\n\n" if mood in MOOD_OPENING else ""
    content.update(customer_message=opening + sc.description.strip(), personality=[MOOD_PERSONALITY[mood]] if opening else [])
    return WorkItem(kind="server", content_key=f"lab:{sc.slug}", scenario_id=sc.id, subject=sc.name, department="Server support", priority=pr,
                    customer_name=name, content=content, arrives_at=at, reply_due_at=at + timedelta(minutes=cfg["ticket_reply"] * REPLY_FACTOR[pr]),
                    due_at=at + timedelta(minutes=cfg["server_resolve"]))
