from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class StudentIn(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    name: str = Field(min_length=1, max_length=120)
    class_level: int = Field(ge=1, le=6)
    lang: str = "en"
    created_at: str


class EventIn(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    student_id: str
    experiment_id: str
    skill_id: str
    question_id: str
    correct: bool
    hint_used: bool = False
    p_before: float = Field(ge=0, le=1)
    p_after: float = Field(ge=0, le=1)
    ts: str


class MasteryIn(BaseModel):
    student_id: str
    skill_id: str
    p_known: float = Field(ge=0, le=1)
    attempts: int = Field(ge=0)
    updated_at: str


class RewardTransactionIn(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=36)
    student_id: str = Field(min_length=1, max_length=36)
    idempotency_key: str = Field(min_length=1, max_length=200)
    reward_type: str = Field(min_length=1, max_length=40)
    xp: int = Field(ge=0)
    coins: int = Field(ge=0)
    details: str
    created_at: str


class LearningActivityIn(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    student_id: str = Field(min_length=1, max_length=36)
    activity_type: Literal[
        "chapter_opened", "chapter_completed", "quiz_answered",
        "chapter_read", "chapter_learned", "chapter_practice",
        "chapter_knowledge_check", "chapter_assessment",
        "practical_attempted", "practical_completed", "learning_time",
    ]
    class_level: int | None = Field(default=None, ge=1, le=6)
    course_id: str | None = Field(default=None, max_length=64)
    lesson_id: str | None = Field(default=None, max_length=120)
    chapter_id: str | None = Field(default=None, max_length=180)
    concept_id: str | None = Field(default=None, max_length=220)
    activity_id: str | None = Field(default=None, max_length=180)
    duration_seconds: int = Field(default=0, ge=0, le=1800)
    result: Literal["correct", "incorrect", "incomplete"] | None = None
    occurred_at: str = Field(min_length=1, max_length=40)


class SyncIn(BaseModel):
    device_id: str = Field(min_length=1, max_length=36)
    students: list[StudentIn] = []
    events: list[EventIn] = []
    mastery: list[MasteryIn] = []
    reward_transactions: list[RewardTransactionIn] = []
    learning_activity_events: list[LearningActivityIn] = []


class SyncOut(BaseModel):
    accepted_events: int
    duplicate_events: int
    students: int
    mastery: int
    accepted_rewards: int = 0
    accepted_activities: int = 0


class HintIn(BaseModel):
    skill_id: str
    question_id: str = ""
    lang: str = "en"
    attempt: int = 1


class HintOut(BaseModel):
    hint: str
    source: str   # "llm" or "static"
