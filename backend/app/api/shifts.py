"""The support desk: shifts with tickets, chats and alerts for technicians; profiles, live view and reviews for administrators."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_admin
from ..models import ScenarioVersion, Shift, ShiftProfile, TrainingProfile, User, WorkItem
from ..services import settings_store
from ..services.scheduler import now, queue_position
from ..services.shifts import dialogue, engine, monitoring, owner, profiles, proof, reviews, skills, training
from ..services.written.constants import label

router = APIRouter(prefix="/api/shifts", tags=["shifts"])
admin = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def shift_out(s: Shift, user: User | None = None) -> dict:
    o = {k: getattr(s, k) for k in ("id", "profile_name", "status", "started_at", "ends_at", "ended_at", "end_reason", "score", "passed", "summary")}
    if user:
        o["technician"], o["email"] = user.full_name or user.username, user.email
    return o


def item_out(db: Session, i: WorkItem, reveal: bool) -> dict:
    """An item as the desk shows it. `reveal`: the shift is over (or an administrator looks), so scores and causes may show."""
    c = i.content
    o = {k: getattr(i, k) for k in ("id", "kind", "department", "priority", "customer_name", "status", "outcome", "arrives_at", "reply_due_at",
                                    "due_at", "first_reply_at", "nudges", "unread", "closed_at", "attempt_id")}
    o["number"] = owner.number(i)
    o["subject"] = "Live chat" if i.kind == "chat" and not reveal else i.subject  # a chat's title gives the cause away
    o["messages"] = [{"id": m.id, "sender": m.sender, "body": m.body, "at": m.at} for m in i.messages]
    if i.kind == "steps":
        o["client"] = f"{label(c['technical_level'])} · {', '.join(label(p) for p in c['personality'])}"
        waiting = not reveal and i.status != "closed" and bool(dialogue.missing(i))  # nobody can find the cause without asking the client
        o["needs_info"] = waiting
        o["findings"] = [] if waiting else [p["description"] for p in c["resolution_points"]]
    if i.kind in ("steps", "server"):
        o["proof_needed"] = proof.needed(i)
        if i.kind == "steps" and o["proof_needed"] and o["findings"]:
            o["check_result"] = proof.check_result(i)
        o["channel"] = c.get("channel", "ticket")
        o["solution_sent"] = bool(i.state.get("solution_id"))
        o["second_issue"] = next(({"title": a["title"], "findings": a["expected"]} for a in i.state.get("asks", []) if a["kind"] == "new"), None)
    elif i.kind == "alert":
        o.update({k: c[k] for k in ("host", "check", "severity", "output")})
        o["runbook"] = c["description"] if reveal or i.status != "firing" else ""
    elif i.kind == "owner":
        o["escalation"] = bool(i.state.get("by_tech"))
        if i.state.get("by_tech"):
            o["subject"] = i.subject
    if i.attempt:
        a = i.attempt
        v = db.get(ScenarioVersion, a.scenario_version_id) if a.scenario_version_id else None
        o["server"] = {"status": a.status, "deadline_at": a.deadline_at, "queue_position": queue_position(db, a),
                       "nodes": [n["name"] for n in ((v.extra or {}).get("nodes") or [])] if v else []}
    o["rating"] = (i.result or {}).get("rating")  # the client's stars show at once, like in a real help desk
    if reveal:
        o["review"] = i.state.get("review")
        o.update(quality=i.quality, timeliness=i.timeliness, score=i.score, result=i.result, difficulty=c.get("difficulty"))
    return o


def desk(db: Session, s: Shift, reveal: bool) -> dict:
    items = [i for i in s.items if i.status != "scheduled"]
    return {**shift_out(s), "now": now(), "config": s.config, "copy_paste": bool(settings_store.get_all(db)["desk_copy_paste"]), "items": [item_out(db, i, reveal) for i in items], "complaints": reviews.complaints(s),
            "hosts": monitoring.hosts(s.items, now()) if s.status == "active" else []}


def own(db: Session, sid: int, user: User) -> Shift:
    s = db.get(Shift, sid)
    if not s or (s.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "no such shift")
    return s


def mine(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> int:
    """For everything that changes a shift: only its own technician may."""
    if own(db, sid, user).user_id != user.id:
        raise HTTPException(403, "only the technician who works the shift can do this")
    engine.advance(db, sid)
    return sid


def _may_start(p: ShiftProfile | None, user: User) -> bool:
    return bool(p) and (p.id == user.mode_id if user.mode_id else p.enabled)  # an assigned mode is the only one


class StartIn(BaseModel):
    profile_id: int


class TextIn(BaseModel):
    body: str = Field(default="", max_length=8000)
    internal: bool = False
    typed: int = 0  # characters typed for this message and the milliseconds it took, measured in the browser
    typed_ms: int = 0
    proof: str = Field(default="", max_length=4000)  # console output or a test result attached to a reply


@router.get("/profiles")
def list_profiles(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [{"id": p.id, "name": p.name, "description": p.description, "config": p.config} for p in profiles.all_profiles(db) if _may_start(p, user)]


@router.get("/training")
def my_training(db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = training.of(db, user)
    return {"name": t.name, "description": t.description}


@router.get("")
def history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [shift_out(s) for s in db.scalars(select(Shift).where(Shift.user_id == user.id).order_by(Shift.id.desc()).limit(100))]


@router.post("", status_code=201)
def start(body: StartIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.get(ShiftProfile, body.profile_id)
    if not _may_start(p, user):
        raise HTTPException(404, "this mode is not available to you")
    t = training.of(db, user)
    return shift_out(engine.start(db, user, p.name, {**profiles.clean(p.config), "training": t.name, "subjects": t.subjects}))


@router.get("/{sid}")
def get(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = own(db, sid, user)
    if s.status == "active" and s.user_id == user.id:
        s.last_seen_at = now()
        db.commit()
    s = engine.advance(db, sid)
    return desk(db, s, reveal=s.status == "completed" or user.role == "admin")


@router.post("/{sid}/end")
def end(sid: int = Depends(mine), db: Session = Depends(get_db)):
    return shift_out(engine.end(db, sid, "ended by the technician"))


class EscalateIn(BaseModel):
    item_id: int
    category: str
    body: str = Field(min_length=1, max_length=4000)


@router.post("/{sid}/escalate", status_code=204)
def escalate(body: EscalateIn, sid: int = Depends(mine), db: Session = Depends(get_db)):
    engine.escalate(db, sid, body.item_id, body.category, body.body.strip())


@router.post("/{sid}/items/{iid}/{action}", status_code=204)
def act(iid: int, action: str, body: TextIn | None = None, sid: int = Depends(mine), db: Session = Depends(get_db)):
    text = (body.body if body else "").strip()
    if action == "accept":
        engine.accept(db, sid, iid)
    elif action == "read":
        engine.mark_read(db, sid, iid)
    elif action == "server":
        engine.open_server(db, sid, iid)
    elif action == "resolve":
        engine.resolve(db, sid, iid, text, body.proof if body else "")
    elif action == "reply":
        if not text:
            raise HTTPException(422, "the message is empty")
        engine.reply(db, sid, iid, text, bool(body and body.internal), body.proof if body else "")
    else:
        raise HTTPException(404, "no such action")
    if body and body.typed > 0 and action in ("reply", "resolve"):
        engine.record_typing(db, iid, body.typed, body.typed_ms)


# --- administrators ---

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    enabled: bool = True
    config: dict = {}


def _profile_out(p: ShiftProfile) -> dict:
    return {"id": p.id, "name": p.name, "description": p.description, "enabled": p.enabled,
            "config": {k: p.config.get(k, f[1]) for k, f in profiles.FIELDS.items()}}  # modes saved before a field existed get its default


def _save(db: Session, p: ShiftProfile, body: ProfileIn) -> dict:
    try:
        p.config = profiles.clean(body.config)
    except ValueError as e:
        raise HTTPException(422, str(e))
    p.name, p.description, p.enabled = body.name.strip(), body.description.strip(), body.enabled
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "there is already a mode with this name")
    return _profile_out(p)


@admin.get("/shift-profiles")
def admin_profiles(db: Session = Depends(get_db)):
    return {"profiles": [_profile_out(p) for p in profiles.all_profiles(db)], "fields": profiles.describe()}


@admin.post("/shift-profiles", status_code=201)
def create_profile(body: ProfileIn, db: Session = Depends(get_db)):
    return _save(db, ShiftProfile(), body)


@admin.put("/shift-profiles/{pid}")
def update_profile(pid: int, body: ProfileIn, db: Session = Depends(get_db)):
    p = db.get(ShiftProfile, pid)
    if not p:
        raise HTTPException(404, "no such mode")
    return _save(db, p, body)


@admin.delete("/shift-profiles/{pid}", status_code=204)
def delete_profile(pid: int, db: Session = Depends(get_db)):
    p = db.get(ShiftProfile, pid)
    if p:
        db.delete(p)
        db.commit()


class TrainingIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    subjects: list[str]
    is_default: bool = False


def _training_out(p: TrainingProfile) -> dict:
    return {"id": p.id, "name": p.name, "description": p.description, "is_default": p.is_default, "subjects": p.subjects or list(training.library.SUBJECTS)}


def _save_training(db: Session, p: TrainingProfile, body: TrainingIn) -> dict:
    try:
        p.subjects = training.clean(body.subjects)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if p.is_default and not body.is_default:
        raise HTTPException(409, "one profile must be the default: make another one the default instead")
    p.name, p.description = body.name.strip(), body.description.strip()
    db.add(p)
    try:
        if body.is_default:
            training.make_default(db, p)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "there is already a training profile with this name")
    return _training_out(p)


@admin.get("/training-profiles")
def admin_training(db: Session = Depends(get_db)):
    return {"profiles": [_training_out(p) for p in training.all_profiles(db)], "subjects": training.subjects(db)}


@admin.post("/training-profiles", status_code=201)
def create_training(body: TrainingIn, db: Session = Depends(get_db)):
    training.all_profiles(db)
    return _save_training(db, TrainingProfile(is_default=False), body)


@admin.put("/training-profiles/{pid}")
def update_training(pid: int, body: TrainingIn, db: Session = Depends(get_db)):
    p = db.get(TrainingProfile, pid)
    if not p:
        raise HTTPException(404, "no such training profile")
    return _save_training(db, p, body)


@admin.delete("/training-profiles/{pid}", status_code=204)
def delete_training(pid: int, db: Session = Depends(get_db)):
    p = db.get(TrainingProfile, pid)
    if p and p.is_default:
        raise HTTPException(409, "the default profile cannot be deleted: make another one the default first")
    if p:
        db.delete(p)
        db.commit()


class AssignTrainingIn(BaseModel):
    training_id: int | None = None


@admin.put("/technicians/{uid}/training", status_code=204)
def assign_training(uid: int, body: AssignTrainingIn, db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or (body.training_id and not db.get(TrainingProfile, body.training_id)):
        raise HTTPException(404, "no such technician or training profile")
    u.training_id = body.training_id
    db.commit()


class ModeIn(BaseModel):
    mode_id: int | None = None


@admin.put("/technicians/{uid}/mode", status_code=204)
def assign_mode(uid: int, body: ModeIn, db: Session = Depends(get_db)):
    """The mode a technician works in; none: they choose among the enabled ones."""
    u = db.get(User, uid)
    if not u or (body.mode_id and not db.get(ShiftProfile, body.mode_id)):
        raise HTTPException(404, "no such technician or mode")
    u.mode_id = body.mode_id
    db.commit()


@admin.get("/performance")
def performance(db: Session = Depends(get_db), mode: str | None = None):
    """Every technician over all their completed shifts (optionally of one mode)."""
    q = select(Shift).where(Shift.status == "completed", Shift.score.is_not(None)).order_by(Shift.id)
    if mode:
        q = q.where(Shift.profile_name == mode)
    by_user: dict[int, list[Shift]] = {}
    for s in db.scalars(q):
        by_user.setdefault(s.user_id, []).append(s)
    out = []
    for u in db.scalars(select(User).where(User.role == "technician").order_by(User.full_name, User.username)):
        shifts = by_user.get(u.id, [])
        total = lambda k: sum(s.summary.get(k) or 0 for s in shifts)
        pct = lambda part, whole: round(100 * part / whole) if whole else None
        waits = [s.summary["first_reply_seconds"] for s in shifts if s.summary.get("first_reply_seconds") is not None]
        stars = [s.summary["rating"] for s in shifts if s.summary.get("rating")]
        kinds = {}
        for k in ("steps", "server", "chat", "alert", "owner"):
            rows = [s.summary["kinds"][k] for s in shifts if k in s.summary.get("kinds", {})]
            n = sum(r["count"] for r in rows)
            kinds[k] = round(sum(r["score"] * r["count"] for r in rows) / n) if n else None
        checks: dict = {}
        for s in shifts:
            for k, c in s.summary.get("qa", {}).items():
                row = checks.setdefault(k, {"label": c["label"], "passed": 0, "count": 0})
                row["passed"], row["count"] = row["passed"] + c["passed"], row["count"] + c["count"]
        done = skills.together([s.summary for s in shifts])
        out.append({
            "skills": done, "advice": skills.advice(checks, done, total("items"), total("late_replies"), total("nudges"), total("priority_right"), total("priority_choices")),
            "qa": [{"key": k, "label": reviews.CHECKS[k], "percent": pct(checks[k]["passed"], checks[k]["count"]) if k in checks else None} for k in reviews.CHECKS],
            "complaints": {k: sum(c["kind"] == k for s in shifts for c in s.summary.get("complaints", [])) for k in ("handling", "escalation", "wording", "delay")},
            "id": u.id, "technician": u.full_name or u.username, "email": u.email, "mode_id": u.mode_id, "training_id": u.training_id, "shifts": len(shifts),
            "passed": sum(bool(s.passed) for s in shifts), "average": round(sum(s.score for s in shifts) / len(shifts), 1) if shifts else None,
            "trend": [s.score for s in shifts[-10:]], "kinds": kinds, "first_reply_seconds": round(sum(waits) / len(waits)) if waits else None,
            "replies_on_time": pct(total("items") - total("late_replies"), total("items")),
            "resolved_on_time": pct(total("items") - total("late_resolutions"), total("items")),
            "right_order": pct(total("priority_right"), total("priority_choices")), "rating": round(sum(stars) / len(stars), 1) if stars else None, "escalations_right": pct(total("escalations_right"), total("escalations")), "unapproved": total("unapproved"), "nudges": total("nudges"), "lost_chats": total("lost_chats"), "cancelled": total("cancelled"),
            "last_shift_at": shifts[-1].started_at if shifts else None,
        })
    return out


@admin.get("/shifts")
def admin_shifts(db: Session = Depends(get_db), limit: int = 100, user_id: int | None = None):
    q = select(Shift, User).join(User).order_by(Shift.id.desc()).limit(min(limit, 500))
    rows = db.execute(q.where(Shift.user_id == user_id) if user_id else q).all()
    out = []
    for s, u in rows:
        o = shift_out(s, u)
        if s.status == "active":
            live = [i for i in s.items if i.status not in ("scheduled", "closed")]
            o["live"] = {k: sum(i.kind in kinds for i in live) for k, kinds in
                         (("tickets", ("steps", "server")), ("chats", ("chat", "owner")), ("alerts", ("alert",)))}
            o["live"]["waiting"] = sum(i.status in ("open", "customer_reply", "ringing", "firing") for i in live)
        out.append(o)
    return out


KINDS = {"ticket": ("steps", "server"), "chat": ("chat", "server"), "alert": ("alert",)}  # a server ticket can come as a chat


@admin.get("/work")
def handled_work(db: Session = Depends(get_db), limit: int = 200, user_id: int | None = None, kind: str = "", reviewed: bool | None = None):
    """The tickets, chats and alerts of finished shifts, newest first, for the administrator's review."""
    q = select(WorkItem, Shift, User).join(Shift, WorkItem.shift_id == Shift.id).join(User, Shift.user_id == User.id)
    q = q.where(Shift.status == "completed", WorkItem.kind.in_(KINDS.get(kind, ("steps", "server", "chat", "alert")))).order_by(WorkItem.arrives_at.desc())
    out, limit = [], max(1, min(limit, 500))
    for i, s, u in db.execute(q.where(Shift.user_id == user_id) if user_id else q).yield_per(200):
        what = "alert" if i.kind == "alert" else "chat" if engine.is_chat(i) else "ticket"
        if kind in KINDS and what != kind or reviewed is not None and bool(i.state.get("review")) != reviewed:
            continue
        out.append({"id": i.id, "shift_id": s.id, "technician": u.full_name or u.username, "mode": s.profile_name, "type": what, "server": i.kind in engine.LAB_KINDS,
                    "number": owner.number(i), "subject": i.subject, "outcome": i.outcome, "arrives_at": i.arrives_at, "score": i.score,
                    "first_reply_seconds": round((i.first_reply_at - i.arrives_at).total_seconds()) if i.first_reply_at else None,
                    "rating": ((i.result or {}).get("rating") or {}).get("stars"), "review": i.state.get("review")})
        if len(out) == limit:
            break
    return out


class ReviewIn(BaseModel):
    comment: str = Field(default="", max_length=2000)


@admin.put("/work/{iid}/review")
def review_work(iid: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Marks a ticket, chat or alert as reviewed; the technician reads the comment in the result of the shift."""
    i = db.get(WorkItem, iid)
    if not i:
        raise HTTPException(404, "no such ticket, chat or alert")
    if i.shift.status != "completed":
        raise HTTPException(409, "the shift is still running: review it when it is over")
    engine.keep(i, review={"comment": body.comment.strip(), "by": user.full_name or user.username, "at": now().isoformat()})
    db.commit()
    return i.state["review"]


@admin.post("/shifts/{sid}/end")
def admin_end(sid: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not db.get(Shift, sid):
        raise HTTPException(404, "no such shift")
    return shift_out(engine.end(db, sid, f"ended by administrator {user.username}"))
