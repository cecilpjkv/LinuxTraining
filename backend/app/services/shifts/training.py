"""Training profiles: which subjects a technician gets. "General" has them all; administrators add others next to it."""
from collections import Counter

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...content import library
from ...content.alerts import ALERTS
from ...content.chats import SCENARIOS as CHATS
from ...models import Scenario, TrainingProfile, User
from . import planner

GENERAL = ("General", "Everything a system engineer handles: Linux servers, websites, mail, databases, DNS, security, cPanel, Plesk and administration tasks.")


def all_profiles(db: Session) -> list[TrainingProfile]:
    """The default first; "General" is created when there is none at all."""
    q = select(TrainingProfile).order_by(TrainingProfile.is_default.desc(), TrainingProfile.name)
    rows = list(db.scalars(q))
    if not rows:
        db.add(TrainingProfile(name=GENERAL[0], description=GENERAL[1], subjects=[], is_default=True))
        try:
            db.commit()
        except IntegrityError:  # another request created it first
            db.rollback()
        rows = list(db.scalars(q))
    return rows


def of(db: Session, user: User) -> TrainingProfile:
    rows = all_profiles(db)
    return next((p for p in rows if p.id == user.training_id), rows[0])


def clean(subjects: list[str]) -> list[str]:
    """Known subjects in their usual order; all of them is stored as an empty list, so later subjects are included too."""
    unknown = set(subjects) - set(library.SUBJECTS)
    if unknown:
        raise ValueError(f"unknown subject {sorted(unknown)[0]}")
    if not subjects:
        raise ValueError("choose at least one subject")
    return [] if len(set(subjects)) == len(library.SUBJECTS) else [s for s in library.SUBJECTS if s in subjects]


def make_default(db: Session, p: TrainingProfile) -> None:
    db.flush()
    db.execute(update(TrainingProfile).where(TrainingProfile.id != p.id).values(is_default=False))
    p.is_default = True


def subjects(db: Session) -> list[dict]:
    """Every subject with how many tickets, chats and servers it has."""
    tickets = Counter(library.ticket_subject(c) for c in planner.cases())
    chats = Counter(library.chat_subject(c) for c in CHATS)
    servers, alerts = Counter(), Counter()
    for category, slug in db.execute(select(Scenario.category, Scenario.slug).where(Scenario.enabled.is_(True), Scenario.current_version_id.is_not(None))):
        for s in library.lab_subjects(category, slug) if library.is_server_issue(category, slug) else ():
            servers[s] += 1
            alerts[s] += slug in ALERTS
    return [{"key": k, "label": label, "tickets": tickets[k], "chats": chats[k], "servers": servers[k], "alerts": alerts[k]} for k, label in library.SUBJECTS.items()]
