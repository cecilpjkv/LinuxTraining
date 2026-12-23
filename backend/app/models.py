"""Database models (spec §18). Attempts keep everything needed for review after the lab is gone."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="technician")  # admin | technician
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    mode_id: Mapped[int | None] = mapped_column(ForeignKey("shift_profiles.id", ondelete="SET NULL"), nullable=True)  # the only mode they may start

    training_id: Mapped[int | None] = mapped_column(ForeignKey("training_profiles.id", ondelete="SET NULL"), nullable=True)  # none: the default one

    attempts: Mapped[list["TrainingAttempt"]] = relationship(back_populates="user")


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # directory name of the package
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(32), index=True)
    difficulty: Mapped[str] = mapped_column(String(16))  # easy | intermediate | advanced | extra-hard
    docker_image: Mapped[str] = mapped_column(String(128))
    time_limit: Mapped[int] = mapped_column(Integer, default=30)  # minutes
    resource_weight: Mapped[int] = mapped_column(Integer, default=1)
    pass_score: Mapped[int] = mapped_column(Integer, default=70)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    current_version_id: Mapped[int | None] = mapped_column(ForeignKey("scenario_versions.id", use_alter=True, name="fk_scenarios_current_version"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    versions: Mapped[list["ScenarioVersion"]] = relationship(back_populates="scenario", foreign_keys="ScenarioVersion.scenario_id",
                                                             cascade="all, delete-orphan")
    current_version: Mapped["ScenarioVersion | None"] = relationship(foreign_keys=[current_version_id], post_update=True)


class ScenarioVersion(Base):
    """An immutable snapshot of a scenario's scripts and scoring: attempts point at the version they ran, so editing a
    scenario never changes how an old attempt is reviewed."""
    __tablename__ = "scenario_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    setup_script: Mapped[str] = mapped_column(Text)
    verify_script: Mapped[str] = mapped_column(Text)
    score_config: Mapped[dict] = mapped_column(JSON)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)  # options from scenario.yaml (capabilities, ports …)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_by: Mapped[str] = mapped_column(String(64), default="seed")
    __table_args__ = (UniqueConstraint("scenario_id", "version"),)

    scenario: Mapped[Scenario] = relationship(back_populates="versions", foreign_keys=[scenario_id])


class TrainingAttempt(Base):
    __tablename__ = "training_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scenario_id: Mapped[int | None] = mapped_column(ForeignKey("scenarios.id", ondelete="SET NULL"), index=True, nullable=True)
    scenario_version_id: Mapped[int | None] = mapped_column(ForeignKey("scenario_versions.id", ondelete="SET NULL"), nullable=True)
    scenario_name: Mapped[str] = mapped_column(String(200), default="")  # kept if the scenario is deleted
    # queued -> provisioning -> ready -> verifying -> completed | failed | timed_out | abandoned | terminated
    status: Mapped[str] = mapped_column(String(16), index=True, default="queued")
    resource_weight: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str] = mapped_column(String(200), default="")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # a terminal was attached
    final_state: Mapped[str] = mapped_column(Text, default="")  # relevant configuration/state collected at the end
    error: Mapped[str] = mapped_column(Text, default="")

    user: Mapped[User] = relationship(back_populates="attempts")
    scenario: Mapped[Scenario | None] = relationship()
    commands: Mapped[list["Command"]] = relationship(back_populates="attempt", order_by="Command.id", cascade="all, delete-orphan")
    verification_results: Mapped[list["VerificationResult"]] = relationship(back_populates="attempt", cascade="all, delete-orphan")
    score: Mapped["Score | None"] = relationship(back_populates="attempt", uselist=False, cascade="all, delete-orphan")
    lab: Mapped["LabContainer | None"] = relationship(back_populates="attempt", uselist=False)


class Command(Base):
    __tablename__ = "commands"
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("training_attempts.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(String(32))
    node: Mapped[str] = mapped_column(String(32), default="")  # the server of a multi-server lab ("" with one)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    command: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text, default="")  # truncated
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cwd: Mapped[str] = mapped_column(String(512), default="")

    attempt: Mapped[TrainingAttempt] = relationship(back_populates="commands")


class VerificationResult(Base):
    __tablename__ = "verification_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("training_attempts.id", ondelete="CASCADE"), index=True)
    check: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200), default="")
    passed: Mapped[bool] = mapped_column(Boolean)
    detail: Mapped[str] = mapped_column(Text, default="")

    attempt: Mapped[TrainingAttempt] = relationship(back_populates="verification_results")


class Score(Base):
    __tablename__ = "scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("training_attempts.id", ondelete="CASCADE"), unique=True)
    total: Mapped[float] = mapped_column(Float)
    maximum: Mapped[float] = mapped_column(Float)
    passed: Mapped[bool] = mapped_column(Boolean)
    breakdown: Mapped[list] = mapped_column(JSON, default=list)  # [{item, label, points, max, reason}]
    verify_output: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    attempt: Mapped[TrainingAttempt] = relationship(back_populates="score")


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LabContainer(Base):
    __tablename__ = "lab_containers"
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("training_attempts.id", ondelete="CASCADE"), unique=True)
    container_name: Mapped[str] = mapped_column(String(64), unique=True)
    container_id: Mapped[str] = mapped_column(String(80), default="")
    image: Mapped[str] = mapped_column(String(128))
    cpu: Mapped[float] = mapped_column(Float)
    memory_mb: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="creating")  # creating | running | destroyed | error
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    destroyed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempt: Mapped[TrainingAttempt] = relationship(back_populates="lab")


# --- shifts: tickets, live chats and monitoring alerts worked in parallel (docs/shifts.md) ---

class ShiftProfile(Base):
    """A mode (newbie … expert): what a shift contains and how hard it is; administrators edit these."""
    __tablename__ = "shift_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # services/shifts/profiles.py: FIELDS
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class TrainingProfile(Base):
    """What a technician is trained in: the subjects their tickets, chats and alerts come from. The mode says how much and how hard."""
    __tablename__ = "training_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    subjects: Mapped[list] = mapped_column(JSON, default=list)  # content/library.py: SUBJECTS; empty: all of them
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)  # for everybody without a profile of their own
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Shift(Base):
    __tablename__ = "shifts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    profile_name: Mapped[str] = mapped_column(String(80))
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # the profile as it was when the shift started
    # active -> grading (labs still being checked) -> completed
    status: Mapped[str] = mapped_column(String(16), index=True, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str] = mapped_column(String(200), default="")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # the desk was open
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)

    user: Mapped[User] = relationship()
    items: Mapped[list["WorkItem"]] = relationship(back_populates="shift", order_by="WorkItem.arrives_at, WorkItem.id",
                                                   cascade="all, delete-orphan")


class WorkItem(Base):
    """One ticket, chat or alert of a shift. `content` is a snapshot, so later content changes never alter a review."""
    __tablename__ = "work_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # steps | server | chat | alert | owner
    content_key: Mapped[str] = mapped_column(String(220))
    subject: Mapped[str] = mapped_column(String(220))
    department: Mapped[str] = mapped_column(String(80), default="")
    priority: Mapped[str] = mapped_column(String(8), default="medium")  # urgent | high | medium | low
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    # scheduled -> open | customer_reply | answered (tickets), ringing | active (chats), firing | acknowledged (alerts) -> closed
    status: Mapped[str] = mapped_column(String(16), index=True, default="scheduled")
    outcome: Mapped[str] = mapped_column(String(16), default="")  # resolved | ended | missed | left | cancelled | expired | lab_failed
    arrives_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reply_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    first_reply_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_nudge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    nudges: Mapped[int] = mapped_column(Integer, default=0)
    unread: Mapped[bool] = mapped_column(Boolean, default=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scenario_id: Mapped[int | None] = mapped_column(ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True)
    attempt_id: Mapped[int | None] = mapped_column(ForeignKey("training_attempts.id", ondelete="SET NULL"), nullable=True)
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    timeliness: Mapped[float | None] = mapped_column(Float, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)

    shift: Mapped[Shift] = relationship(back_populates="items")
    attempt: Mapped[TrainingAttempt | None] = relationship()
    messages: Mapped[list["WorkMessage"]] = relationship(back_populates="item", order_by="WorkMessage.id", cascade="all, delete-orphan")


class WorkMessage(Base):
    __tablename__ = "work_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("work_items.id", ondelete="CASCADE"), index=True)
    sender: Mapped[str] = mapped_column(String(10))  # customer | staff | note | system
    body: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    item: Mapped[WorkItem] = relationship(back_populates="messages")
