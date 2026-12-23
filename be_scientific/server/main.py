"""FastAPI backend: receives offline progress, serves dashboards, gives tutor hints.

Run:   uvicorn server.main:app --host 0.0.0.0 --port 8000
Env:   DATABASE_URL (PostgreSQL in production), API_KEY (optional sync secret),
       DASHBOARD_API_KEY (server-only dashboard credential), LLM_* (see tutor.py).
"""
from __future__ import annotations

import hmac
import os
from collections import defaultdict

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import tutor
from .database import Base, make_engine, make_session_factory
from .models import Event, LearningActivity, Mastery, RewardTransaction, Student
from .schemas import HintIn, HintOut, SyncIn, SyncOut


def create_app(database_url: str | None = None) -> FastAPI:
    engine = make_engine(database_url)
    Base.metadata.create_all(engine)
    SessionLocal = make_session_factory(engine)
    app = FastAPI(title="Be Scientific API", version="0.1.0")
    app.state.engine = engine

    def get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    def check_key(x_api_key: str | None = Header(default=None)):
        expected = os.getenv("API_KEY")
        if expected and x_api_key != expected:
            raise HTTPException(status_code=401, detail="invalid API key")

    def check_dashboard_access(x_api_key: str | None = Header(default=None)):
        expected = os.getenv("DASHBOARD_API_KEY")
        if not expected:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Dashboard access is unavailable until the server-only "
                    "DASHBOARD_API_KEY is configured."
                ),
            )
        if x_api_key is None or not hmac.compare_digest(x_api_key, expected):
            raise HTTPException(status_code=401, detail="invalid dashboard credentials")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/sync", response_model=SyncOut, dependencies=[Depends(check_key)])
    def sync(payload: SyncIn, db: Session = Depends(get_db)):
        """Idempotent upload: safe to retry, events are de-duplicated by client UUID."""
        for s in payload.students:
            row = db.get(Student, s.id)
            if row is None:
                db.add(Student(id=s.id, name=s.name, class_level=s.class_level, lang=s.lang,
                               created_at=s.created_at, device_id=payload.device_id))
            else:
                row.name, row.class_level, row.lang = s.name, s.class_level, s.lang
        db.flush()

        known_students = {r for r in db.scalars(select(Student.id))}
        accepted = dupes = 0
        for e in payload.events:
            if e.student_id not in known_students:
                raise HTTPException(422, f"event {e.id} references unknown student {e.student_id}")
            if db.get(Event, e.id) is not None:
                dupes += 1
                continue
            db.add(Event(**e.model_dump()))
            accepted += 1

        m_count = 0
        for m in payload.mastery:
            if m.student_id not in known_students:
                raise HTTPException(422, f"mastery references unknown student {m.student_id}")
            row = db.get(Mastery, (m.student_id, m.skill_id))
            if row is None:
                db.add(Mastery(**m.model_dump()))
                m_count += 1
            elif m.updated_at >= row.updated_at:       # last-writer-wins by timestamp (ISO-8601 UTC)
                row.p_known, row.attempts, row.updated_at = m.p_known, m.attempts, m.updated_at
                m_count += 1
        reward_count = 0
        for reward in payload.reward_transactions:
            if reward.student_id not in known_students:
                raise HTTPException(
                    422,
                    f"reward {reward.transaction_id} references unknown student "
                    f"{reward.student_id}",
                )
            duplicate = db.scalar(
                select(RewardTransaction).where(
                    (RewardTransaction.transaction_id == reward.transaction_id)
                    | (
                        (RewardTransaction.student_id == reward.student_id)
                        & (RewardTransaction.idempotency_key
                           == reward.idempotency_key)
                    )
                )
            )
            if duplicate is not None:
                continue
            db.add(RewardTransaction(**reward.model_dump()))
            reward_count += 1
        activity_count = 0
        for activity in payload.learning_activity_events:
            if activity.student_id not in known_students:
                raise HTTPException(
                    422,
                    f"activity {activity.id} references unknown student "
                    f"{activity.student_id}",
                )
            if db.get(LearningActivity, activity.id) is not None:
                continue
            db.add(LearningActivity(**activity.model_dump()))
            activity_count += 1
        db.commit()
        return SyncOut(accepted_events=accepted, duplicate_events=dupes,
                       students=len(payload.students), mastery=m_count,
                       accepted_rewards=reward_count,
                       accepted_activities=activity_count)

    @app.get(
        "/v1/students/{student_id}/mastery",
        dependencies=[Depends(check_dashboard_access)],
    )
    def student_mastery(student_id: str, db: Session = Depends(get_db)):
        if db.get(Student, student_id) is None:
            raise HTTPException(404, "student not found")
        rows = db.scalars(select(Mastery).where(Mastery.student_id == student_id))
        return {r.skill_id: {"p_known": r.p_known, "attempts": r.attempts} for r in rows}

    @app.get("/v1/dashboard", dependencies=[Depends(check_dashboard_access)])
    def dashboard(class_level: int | None = None, db: Session = Depends(get_db)):
        """Teacher analytics: per-student average mastery and weakest skill, plus skill averages."""
        q = select(Student)
        if class_level is not None:
            q = q.where(Student.class_level == class_level)
        students = list(db.scalars(q))
        ids = [s.id for s in students]
        by_student: dict[str, list[Mastery]] = defaultdict(list)
        if ids:
            for m in db.scalars(select(Mastery).where(Mastery.student_id.in_(ids), Mastery.attempts > 0)):
                by_student[m.student_id].append(m)
        rows, skill_vals = [], defaultdict(list)
        activity_by_student: dict[str, list[LearningActivity]] = defaultdict(list)
        if ids:
            for activity in db.scalars(
                select(LearningActivity).where(
                    LearningActivity.student_id.in_(ids)
                )
            ):
                activity_by_student[activity.student_id].append(activity)
        for s in students:
            ms = by_student.get(s.id, [])
            activities = activity_by_student.get(s.id, [])
            for m in ms:
                skill_vals[m.skill_id].append(m.p_known)
            rows.append({
                "id": s.id, "name": s.name, "class_level": s.class_level,
                "avg_mastery": sum(m.p_known for m in ms) / len(ms) if ms else None,
                "weakest_skill": min(ms, key=lambda m: m.p_known).skill_id if ms else None,
                "attempts": sum(m.attempts for m in ms),
                "chapters_opened": len({
                    activity.chapter_id for activity in activities
                    if activity.activity_type == "chapter_opened"
                    and activity.chapter_id
                }),
                "chapters_completed": len({
                    activity.chapter_id for activity in activities
                    if activity.activity_type == "chapter_completed"
                    and activity.chapter_id
                }),
                "practical_attempts": sum(
                    activity.activity_type in {
                        "practical_attempted", "practical_completed"
                    }
                    for activity in activities
                ),
                "practical_completions": sum(
                    activity.activity_type == "practical_completed"
                    for activity in activities
                ),
                "learning_time_seconds": sum(
                    activity.duration_seconds for activity in activities
                    if activity.activity_type == "learning_time"
                )})
        return {"students": rows,
                "skill_average": {k: sum(v) / len(v) for k, v in skill_vals.items()}}

    @app.post("/v1/tutor/hint", response_model=HintOut, dependencies=[Depends(check_key)])
    def hint(body: HintIn):
        res = tutor.get_hint(body.skill_id, body.lang, body.attempt)
        if res is None:
            raise HTTPException(404, "unknown skill")
        return HintOut(hint=res[0], source=res[1])

    return app


app = create_app()
