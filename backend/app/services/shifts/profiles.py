"""Modes (newbie … expert): how much work a shift brings, how hard it is, the time targets and the clients' mood.
Administrators edit them; a running shift keeps the values it started with."""
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...content.characters import CHARACTERS
from ...models import ShiftProfile

STREAMS = {"ticket_every": ("steps", "server"), "chat_every": ("chat", "web_chats"), "alert_every": ("alert",)}  # frequency -> what it counts
LAST_CALL = 5  # minutes before the end when nothing new arrives any more
LEVELS = ["easy", "mixed", "hard"]
MOODS = ["calm", "normal", "tense", "furious"]

# key: (kind, default, minimum/choices, maximum, label, help, group)
FIELDS: dict[str, tuple] = {
    "minutes": (int, 60, 10, 240, "Shift length (minutes)", "", "Shift"),
    "arrival_percent": (int, 60, 10, 80, "Work arrives in the first … % of the shift", "Lower means more at the same time; a frequency below replaces it", "Shift"),
    "pass_score": (int, 70, 1, 100, "Pass mark (%)", "", "Shift"),
    "client_character": (str, "mixed", ["mixed", *CHARACTERS], None, "Client character",
                         "How patient clients are and how they rate; mixed: a different one each time", "Shift"),
    "ticket_every": (int, 0, 0, 120, "A new ticket every … minutes", "Steps and server tickets together; 0: spread evenly", "Frequency"),
    "chat_every": (int, 0, 0, 120, "A new chat every … minutes", "0: spread evenly", "Frequency"),
    "alert_every": (int, 0, 0, 120, "A new alert every … minutes", "0: spread evenly", "Frequency"),
    "tickets_open": (int, 0, 0, 20, "Open tickets at a time", "The next one waits until one is closed; 0: no limit", "Frequency"),
    "chats_open": (int, 0, 0, 10, "Open chats at a time", "The next one waits until one is closed; 0: no limit", "Frequency"),
    "steps": (int, 3, 0, 20, "Steps tickets", "Answered in writing with the steps that fix the problem", "Tickets"),
    "steps_level": (str, "mixed", LEVELS, None, "Steps ticket difficulty", "", "Tickets"),
    "server": (int, 1, 0, 6, "Server tickets", "A broken Docker server to repair", "Tickets"),
    "server_level": (str, "mixed", LEVELS, None, "Server ticket difficulty", "", "Tickets"),
    "ticket_mood": (str, "normal", MOODS, None, "Client frustration", "Sets the client's tone and how soon they chase", "Tickets"),
    "ticket_questions": (int, 2, 0, 5, "Client follow-ups per ticket", "Doubts, other problems and long messages the client sends back", "Tickets"),
    "business": (int, 1, 0, 6, "Billing, sales and decision requests", "Clients who ask for something the technician must escalate to the owner", "Tickets"),
    "proof": (str, "yes", ["yes", "no"], None, "Clients want proof of the fix", "Console output or a test result in the reply; without it they say the technician is lying", "Tickets"),
    "ticket_reply": (int, 10, 1, 120, "First response (minutes)", "For medium priority; urgent gets half, high three quarters, low a quarter more", "Tickets"),
    "ticket_resolve": (int, 25, 5, 240, "Resolution, steps tickets (minutes)", "", "Tickets"),
    "server_resolve": (int, 35, 5, 240, "Resolution, server tickets (minutes)", "", "Tickets"),
    "chat": (int, 3, 0, 20, "Live chats", "", "Chats"),
    "chat_level": (str, "mixed", LEVELS, None, "Chat difficulty", "", "Chats"),
    "chat_mood": (str, "normal", MOODS, None, "Client frustration", "Sets the client's tone and how soon they give up", "Chats"),
    "chat_reply": (int, 60, 10, 600, "First response (seconds)", "", "Chats"),
    "chat_resolve": (int, 15, 3, 120, "Resolution (minutes)", "", "Chats"),
    "owner": (int, 2, 0, 8, "Times the company owner writes", "Complains about neglected tickets, asks for explanations, gives tasks", "Owner"),
    "owner_mood": (str, "normal", MOODS, None, "Owner's mood", "Sets the tone and how soon they insist", "Owner"),
    "owner_reply": (int, 120, 15, 900, "First response (seconds)", "", "Owner"),
    "web_chats": (int, 1, 0, 4, "Website chats with a server", "A client in the live chat whose website is broken on a Docker server you repair", "Chats"),
    "cancel_after": (int, 5, 0, 60, "Clients cancel after … minutes", "Counted from the missed resolution time; 0: they never cancel", "Shift"),
    "alert": (int, 1, 0, 6, "Monitoring alerts", "An alert whose Docker server has to be repaired", "Alerts"),
    "alert_level": (str, "mixed", LEVELS, None, "Alert difficulty", "", "Alerts"),
    "alert_reply": (int, 3, 1, 60, "First response: acknowledge (minutes)", "", "Alerts"),
    "alert_resolve": (int, 35, 5, 240, "Resolution (minutes)", "", "Alerts"),
    "servers_at_once": (int, 2, 1, 4, "Docker servers one technician may run at once",
                        "The limits under Settings still apply to everybody together", "Alerts"),
}

_CALM = dict(ticket_mood="calm", chat_mood="calm", owner_mood="calm")
DEFAULT_PROFILES = [
    ("Newbie", "First day: two easy tickets and one patient chat.",
     dict(minutes=30, arrival_percent=50, pass_score=50, steps=2, steps_level="easy", business=0, server=0, web_chats=0, cancel_after=0, chat=1, chat_level="easy", alert=0, owner=0,
          ticket_questions=1, ticket_reply=15, ticket_resolve=25, chat_reply=180, chat_resolve=20, **_CALM)),
    ("Beginner", "Easy tickets and chats side by side, a first alert and a word from the owner.",
     dict(minutes=45, arrival_percent=50, pass_score=55, steps=2, steps_level="easy", business=0, server=0, server_level="easy", cancel_after=15, chat=2, chat_level="easy", owner=1, owner_reply=240, alert=1, alert_level="easy",
          ticket_questions=1, ticket_reply=15, ticket_resolve=30, chat_reply=120, chat_resolve=20, alert_reply=8, alert_resolve=40, **_CALM)),
    ("Learner", "All kinds of work together, still on the easy side.",
     dict(pass_score=60, cancel_after=10, steps_level="easy", server_level="easy", chat=2, chat_level="easy", owner=1, alert_level="easy", ticket_reply=12,
          chat_reply=90, alert_reply=5)),
    ("Trainee", "A normal hour on the desk.", {}),
    ("Tech", "Ninety full minutes with tense clients.",
     dict(minutes=90, web_chats=2, steps=5, ticket_questions=3, business=2, chat=4, owner=3, owner_mood="tense", alert=2, ticket_mood="tense", chat_mood="tense", ticket_reply=8, ticket_resolve=20)),
    ("Expert", "Two hours of hard work, furious clients, an angry owner and two broken servers at once.",
     dict(minutes=120, pass_score=75, web_chats=2, cancel_after=3, steps=6, ticket_questions=4, business=3, steps_level="hard", server=2, server_level="hard", chat=6, chat_level="hard", owner=4, owner_mood="furious", owner_reply=60, alert=2,
          alert_level="hard", ticket_mood="furious", chat_mood="furious", ticket_reply=6, ticket_resolve=20, server_resolve=45,
          chat_reply=45, chat_resolve=12, alert_reply=2, alert_resolve=45)),
]


def clean(config: dict) -> dict:
    """A complete, valid config; ValueError explains what is wrong."""
    unknown = set(config) - set(FIELDS)
    if unknown:
        raise ValueError(f"unknown field {sorted(unknown)[0]}")
    out = {}
    for k, (typ, default, lo, hi, label, _help, group) in FIELDS.items():
        v = config.get(k, default)
        if typ is int:
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise ValueError(f"{group}, {label}: not a number")
            if not lo <= v <= hi:
                raise ValueError(f"{group}, {label}: {v} is outside {lo}-{hi}")
        elif v not in lo:
            raise ValueError(f"{group}, {label}: choose one of {', '.join(lo)}")
        out[k] = v
    if not any(out[k] for k in ("steps", "server", "web_chats", "chat", "alert")):
        raise ValueError("the mode needs at least one ticket, chat or alert")
    for k, kinds in STREAMS.items():
        n = sum(out[kind] for kind in kinds)
        if n * out[k] > out["minutes"] - LAST_CALL:
            most = (out["minutes"] - LAST_CALL) // n
            raise ValueError(f"{FIELDS[k][4].replace('…', str(out[k]))}: {n} of them do not fit into {out['minutes']} minutes. Choose {most} or less, fewer of them, or a longer shift")
    return out


def describe() -> list[dict]:
    return [{"key": k, "type": t.__name__, "default": d, "min": lo if t is int else None, "max": hi,
             "choices": lo if t is str else None, "label": label, "help": h, "group": g} for k, (t, d, lo, hi, label, h, g) in FIELDS.items()]


def all_profiles(db: Session) -> list[ShiftProfile]:
    """Every mode; the defaults are created when there is none at all."""
    q = select(ShiftProfile).order_by(ShiftProfile.id)
    rows = list(db.scalars(q))
    if not rows:
        db.add_all([ShiftProfile(name=n, description=d, config=clean(c)) for n, d, c in DEFAULT_PROFILES])
        try:
            db.commit()
        except IntegrityError:  # another request created them first
            db.rollback()
        rows = list(db.scalars(q))
    return rows
