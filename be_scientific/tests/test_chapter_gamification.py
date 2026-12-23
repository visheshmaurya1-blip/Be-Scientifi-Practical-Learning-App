from datetime import datetime

import pytest

from bescientific.db import Database
from bescientific.game import CHAPTER_QUEST_BONUS, CHAPTER_TASK_REWARDS
from bescientific.sync import SyncClient


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


def _lesson(database, class_level=1, course_id="math"):
    course = database.study_courses(class_level)[course_id]
    return course.lessons[0]


def _evidence(database, student_id, lesson, evidence_type, correct=None,
              course_id="math", class_level=1, evidence_id=None):
    return database.record_chapter_evidence(
        student_id,
        class_level,
        course_id,
        lesson.id,
        evidence_type,
        evidence_id or f"{evidence_type}:{class_level}:{course_id}:{lesson.id}",
        correct,
    )


def test_chapter_quest_rewards_are_once_only_and_complete_from_evidence(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)
    expected_xp = sum(reward[0] for reward in CHAPTER_TASK_REWARDS.values())
    expected_coins = sum(reward[1] for reward in CHAPTER_TASK_REWARDS.values())

    for task in ("read", "learn", "practice", "knowledge_check", "assessment"):
        correct = True if task in {"knowledge_check", "assessment"} else None
        outcome = _evidence(db, student_id, lesson, task, correct)
        assert outcome["task_completed"]
        repeat = _evidence(
            db, student_id, lesson, task, correct,
            evidence_id=f"retry:{task}",
        )
        assert repeat["accepted"]
        assert not repeat["task_completed"]
        assert repeat["reward"] == {"xp": 0, "coins": 0}

    quest = db.chapter_quest(student_id, 1, "math", lesson.id)
    assert quest["completed"]
    assert all(task["completed"] for task in quest["tasks"])
    assert db.get_stats(student_id)["xp"] == expected_xp + CHAPTER_QUEST_BONUS[0]
    assert db.get_stats(student_id)["coins"] == expected_coins + CHAPTER_QUEST_BONUS[1]
    assert db.rewards_summary(student_id)["stars"] == 1


def test_incorrect_assessment_does_not_complete_or_award_and_duplicate_ids_are_ignored(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)

    failed = _evidence(db, student_id, lesson, "assessment", correct=False)
    assert failed["accepted"]
    assert not failed["task_completed"]
    assert failed["reward"] == {"xp": 0, "coins": 0}
    retry_same_evidence = _evidence(
        db, student_id, lesson, "assessment", correct=True
    )
    assert not retry_same_evidence["accepted"]
    assert not retry_same_evidence["task_completed"]
    passed = _evidence(
        db, student_id, lesson, "assessment", correct=True,
        evidence_id="assessment:corrected",
    )
    assert passed["task_completed"]
    assert db.get_stats(student_id)["xp"] == CHAPTER_TASK_REWARDS["assessment"][0]


def test_concept_mastery_advances_only_with_assessment_evidence(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)

    assert _evidence(db, student_id, lesson, "learn")["concepts_improved"][0][
        "status"
    ] == "learning"
    assert _evidence(db, student_id, lesson, "practice", correct=True)[
        "concepts_improved"
    ][0]["status"] == "practiced"
    assert _evidence(db, student_id, lesson, "knowledge_check", correct=True)[
        "concepts_improved"
    ][0]["status"] == "understood"
    mastered = _evidence(db, student_id, lesson, "assessment", correct=True)
    assert mastered["concepts_improved"][0]["status"] == "mastered"
    concept = db.concept_mastery_for_chapter(
        student_id, 1, "math", lesson.id
    )[0]
    assert concept["status"] == "mastered"
    assert concept["evidence_count"] == 4


def test_assessment_alone_does_not_bypass_practice_and_knowledge_check(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)

    _evidence(db, student_id, lesson, "learn")
    _evidence(db, student_id, lesson, "assessment", correct=True)
    mastery = db.concept_mastery_for_chapter(
        student_id, 1, "math", lesson.id
    )
    assert mastery[0]["status"] == "learning"

    _evidence(db, student_id, lesson, "practice", correct=True)
    _evidence(db, student_id, lesson, "knowledge_check", correct=True)
    mastery = db.concept_mastery_for_chapter(
        student_id, 1, "math", lesson.id
    )
    assert mastery[0]["status"] == "mastered"


def test_quest_badges_are_added_without_removing_quiz_rewards(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)
    for task in ("read", "learn", "practice", "knowledge_check", "assessment"):
        _evidence(
            db, student_id, lesson, task,
            True if task in {"knowledge_check", "assessment"} else None,
        )
    stats = db.get_stats(student_id)
    assert "curious_explorer" in stats["badges"]
    assert db.rewards_summary(student_id)["earned_xp"] == stats["xp"]


def test_daily_challenge_is_stable_and_awards_once(db):
    student_id = db.create_student("Asha", 3)
    first = db.daily_challenge(student_id)
    again = db.daily_challenge(student_id)
    assert first == again

    course = db.study_courses(3)[first["course_id"]]
    lesson = next(item for item in course.lessons if item.id == first["lesson_id"])
    result = _evidence(
        db, student_id, lesson, first["task_key"],
        course_id=first["course_id"], class_level=3,
    )
    assert result["reward"]["xp"] >= CHAPTER_TASK_REWARDS[first["task_key"]][0]
    assert db.daily_challenge(student_id)["completed"]

    retry = _evidence(
        db, student_id, lesson, first["task_key"],
        course_id=first["course_id"], class_level=3,
        evidence_id=f"repeat:{first['challenge_id']}",
    )
    assert retry["reward"] == {"xp": 0, "coins": 0}
    assert db._conn.execute(
        "SELECT COUNT(*) FROM reward_transactions WHERE student_id=? "
        "AND reward_type='daily_challenge'",
        (student_id,),
    ).fetchone()[0] == 1


def test_reward_ledger_survives_restart_and_sync_retries(tmp_path):
    path = tmp_path / "chapter-rewards.db"
    database = Database(path)
    student_id = database.create_student("Asha", 1)
    lesson = _lesson(database)
    result = _evidence(database, student_id, lesson, "read")
    assert result["reward"]["xp"] > 0
    before = database.get_stats(student_id)
    batch = database.unsynced_batch()
    assert len(batch["reward_transactions"]) == 1

    def offline(*args, **kwargs):
        raise ConnectionError("offline")

    failed = SyncClient(database, "http://offline", post=offline).sync_once()
    assert not failed.ok
    assert database.pending_counts() > 0
    database.close()

    reopened = Database(path)
    assert reopened.get_stats(student_id)["xp"] == before["xp"]
    assert _evidence(
        reopened, student_id, lesson, "read"
    )["reward"] == {"xp": 0, "coins": 0}
    assert len(reopened.unsynced_batch()["reward_transactions"]) == 1
    reopened.close()


def test_learning_map_and_rewards_summary_reflect_quest_state(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)
    before = db.learning_journey(student_id, 1)
    first = next(item for item in before if item["lesson_id"] == lesson.id
                 and item["course_id"] == "math")
    assert first["state"] == "upcoming"

    _evidence(db, student_id, lesson, "read")
    after = db.learning_journey(student_id, 1)
    current = next(item for item in after if item["lesson_id"] == lesson.id
                   and item["course_id"] == "math")
    assert current["state"] == "current"
    summary = db.rewards_summary(student_id)
    assert summary["earned_xp"] == CHAPTER_TASK_REWARDS["read"][0]
    assert summary["earned_coins"] == CHAPTER_TASK_REWARDS["read"][1]


def test_invalid_and_non_curriculum_evidence_is_rejected(db):
    student_id = db.create_student("Asha", 1)
    lesson = _lesson(db)
    with pytest.raises(ValueError, match="Unknown chapter evidence"):
        _evidence(db, student_id, lesson, "repeated_tap")
    with pytest.raises(ValueError, match="not in the active curriculum"):
        db.record_chapter_evidence(
            student_id, 1, "math", "missing", "read", "read:missing"
        )
