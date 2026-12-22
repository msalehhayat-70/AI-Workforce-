"""SQLAlchemy models. Tables ka asal source `alembic/sql/*.sql` hai; yeh models usay mirror karte hain.
Dono mein farq na aaye is liye tests/test_schema_parity.py table aur column naam match karta hai."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _fk(target: str, ondelete: str, nullable: bool = False):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = _created_at()


# Email case-insensitive unique: "Ali@x.com" aur "ali@X.com" ek hi user hain.
Index("uq_users_email_lower", func.lower(User.email), unique=True)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_tokens_user", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'planning', 'waiting_input', 'running', 'waiting_approval', "
            "'needs_review', 'completed', 'failed', 'cancelled')",
            name="ck_tasks_status",
        ),
        CheckConstraint("budget_usd >= 0", name="ck_tasks_budget"),
        CheckConstraint("attempts >= 0", name="ck_tasks_attempts"),
        Index("ix_tasks_user_created", "user_id", "created_at"),
        Index("ix_tasks_status_locked", "status", "locked_until"),
        Index("ix_tasks_queue", "created_at", postgresql_where=text("status = 'queued'")),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    request: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="queued")
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    delivery: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))  # {"channel": "email", "to": ...} | {"channel": "webhook"}; bhejna sirf approval ke baad
    budget_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default="0.5")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    attempt_base: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")  # retry ke baad ginti: is round ki koshishen = attempts - attempt_base
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class TaskStep(Base):
    __tablename__ = "task_steps"
    __table_args__ = (
        UniqueConstraint("task_id", "step_key", name="uq_task_steps_task_key"),
        CheckConstraint(
            "agent IN ('manager', 'research', 'data_analyst', 'content', 'seo', 'developer', 'qa')",
            name="ck_task_steps_agent",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'skipped')", name="ck_task_steps_status"
        ),
        CheckConstraint("retry_count >= 0", name="ck_task_steps_retry"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    task_id: Mapped[uuid.UUID] = _fk("tasks.id", "CASCADE")
    step_key: Mapped[str] = mapped_column(Text, nullable=False)
    agent: Mapped[str] = mapped_column(Text, nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    depends_on: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_task_id", "task_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[uuid.UUID] = _fk("tasks.id", "CASCADE")
    step_id: Mapped[uuid.UUID | None] = _fk("task_steps.id", "SET NULL", nullable=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = _created_at()


class LlmUsage(Base):
    __tablename__ = "llm_usage"
    __table_args__ = (
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_llm_usage_tokens"),
        CheckConstraint("cost_usd >= 0", name="ck_llm_usage_cost"),
        Index("ix_llm_usage_task", "task_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    task_id: Mapped[uuid.UUID] = _fk("tasks.id", "CASCADE")
    step_id: Mapped[uuid.UUID | None] = _fk("task_steps.id", "SET NULL", nullable=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, server_default="0")
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created_at()


class ToolCall(Base):
    __tablename__ = "tool_calls"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'error')", name="ck_tool_calls_status"),
        Index("ix_tool_calls_step", "step_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    step_id: Mapped[uuid.UUID] = _fk("task_steps.id", "CASCADE")
    tool_name: Mapped[str] = mapped_column(Text, nullable=False)
    input: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    output_summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created_at()


class QaReview(Base):
    __tablename__ = "qa_reviews"
    __table_args__ = (
        CheckConstraint("verdict IN ('pass', 'fail')", name="ck_qa_reviews_verdict"),
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_qa_reviews_score"),
        CheckConstraint("revision_no >= 0", name="ck_qa_reviews_revision"),
        Index("ix_qa_reviews_step", "step_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    step_id: Mapped[uuid.UUID] = _fk("task_steps.id", "CASCADE")
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    issues: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _created_at()


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_approvals_status"),
        CheckConstraint("delivery_status IN ('none', 'queued', 'sending', 'sent', 'failed')", name="ck_approvals_delivery_status"),
        CheckConstraint("delivery_status = 'none' OR status = 'approved'", name="ck_approvals_delivery_needs_approval"),
        Index("ix_approvals_task", "task_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    task_id: Mapped[uuid.UUID] = _fk("tasks.id", "CASCADE")
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    decided_by: Mapped[uuid.UUID | None] = _fk("users.id", "SET NULL", nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="none")
    delivery_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    delivery_error: Mapped[str | None] = mapped_column(Text)
    deliver_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("format IN ('pdf', 'docx')", name="ck_reports_format"),
        CheckConstraint("version >= 1", name="ck_reports_version"),
        Index("ix_reports_task", "task_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    task_id: Mapped[uuid.UUID] = _fk("tasks.id", "CASCADE")
    format: Mapped[str] = mapped_column(Text, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = _created_at()


class File(Base):
    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint("size_bytes >= 0", name="ck_files_size"),
        Index("ix_files_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    task_id: Mapped[uuid.UUID | None] = _fk("tasks.id", "CASCADE", nullable=True)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (Index("ix_memories_user", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_task_id: Mapped[uuid.UUID | None] = _fk("tasks.id", "SET NULL", nullable=True)
    created_at: Mapped[datetime] = _created_at()
