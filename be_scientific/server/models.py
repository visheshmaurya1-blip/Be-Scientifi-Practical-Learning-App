from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Student(Base):
    __tablename__ = "students"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    class_level: Mapped[int] = mapped_column(Integer)
    lang: Mapped[str] = mapped_column(String(8), default="en")
    created_at: Mapped[str] = mapped_column(String(40))
    device_id: Mapped[str] = mapped_column(String(36), index=True)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)          # client UUID => idempotent upload
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id"), index=True)
    experiment_id: Mapped[str] = mapped_column(String(64))
    skill_id: Mapped[str] = mapped_column(String(64), index=True)
    question_id: Mapped[str] = mapped_column(String(64))
    correct: Mapped[bool] = mapped_column(Boolean)
    hint_used: Mapped[bool] = mapped_column(Boolean, default=False)
    p_before: Mapped[float] = mapped_column(Float)
    p_after: Mapped[float] = mapped_column(Float)
    ts: Mapped[str] = mapped_column(String(40))


class Mastery(Base):
    __tablename__ = "mastery"
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    p_known: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[str] = mapped_column(String(40))


class RewardTransaction(Base):
    __tablename__ = "reward_transactions"
    __table_args__ = (
        UniqueConstraint("student_id", "idempotency_key",
                         name="uq_reward_student_idempotency"),
    )
    transaction_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    reward_type: Mapped[str] = mapped_column(String(40))
    xp: Mapped[int] = mapped_column(Integer)
    coins: Mapped[int] = mapped_column(Integer)
    details: Mapped[str] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(String(40))


class LearningActivity(Base):
    __tablename__ = "learning_activity_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id"), index=True)
    activity_type: Mapped[str] = mapped_column(String(32), index=True)
    class_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    course_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lesson_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    chapter_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    concept_id: Mapped[str | None] = mapped_column(String(220), nullable=True)
    activity_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    occurred_at: Mapped[str] = mapped_column(String(40))
