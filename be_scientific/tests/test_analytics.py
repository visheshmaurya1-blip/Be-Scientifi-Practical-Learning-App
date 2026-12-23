import pytest

from bescientific.analytics import build_student_analytics, recommend_learning
from bescientific.db import Database


def _snapshot(language="en"):
    return {
        "student_name": "Asha",
        "language": language,
        "class_level": 3,
        "chapters": [
            {
                "chapter_id": "math-1",
                "course_id": "math",
                "subject_name": "Mathematics",
                "lesson_id": "m01",
                "chapter_title": "Chapter one",
                "status": "completed",
                "completion_percentage": 100,
                "chapter_number": 1,
            },
            {
                "chapter_id": "math-2",
                "course_id": "math",
                "subject_name": "Mathematics",
                "lesson_id": "m02",
                "chapter_title": "Chapter two",
                "status": "started",
                "completion_percentage": 25,
                "chapter_number": 2,
            },
            {
                "chapter_id": "science-1",
                "course_id": "science",
                "subject_name": "Science",
                "lesson_id": "s01",
                "chapter_title": "Science chapter",
                "status": "not_started",
                "completion_percentage": 0,
                "chapter_number": 1,
            },
        ],
        "concepts": [
            {
                "concept_id": "c1",
                "chapter_id": "math-1",
                "objective": "Count objects",
                "status": "mastered",
                "evidence_count": 4,
            },
            {
                "concept_id": "c2",
                "chapter_id": "math-2",
                "objective": "Compare lengths",
                "status": "learning",
                "evidence_count": 1,
            },
            {
                "concept_id": "c3",
                "chapter_id": "science-1",
                "objective": "Observe nature",
                "status": "not_started",
                "evidence_count": 0,
            },
        ],
        "quiz_attempts": 3,
        "quiz_correct": 1,
        "assessment_attempts": 2,
        "assessment_correct": 1,
        "knowledge_check_attempts": 2,
        "knowledge_check_correct": 2,
        "practical_attempts": 4,
        "practical_completions": 2,
        "learning_streak": 3,
        "time_spent_seconds": 2400,
        "today_time_seconds": 1200,
        "daily_goal_minutes": 20,
        "recent_activities": [{"activity_type": "chapter_opened"}],
        "weak_skills": [{"skill_id": "fractions", "skill_name": "Fractions"}],
    }


def test_analytics_report_calculates_progress_and_performance():
    report = build_student_analytics(_snapshot())

    assert report["chapters_opened"] == 2
    assert report["chapters_completed"] == 1
    assert report["concepts_learned"] == 2
    assert [item["concept_id"] for item in report["concepts_requiring_revision"]] == ["c2"]
    assert [item["concept_id"] for item in report["strong_concepts"]] == ["c1"]
    assert report["subject_progress"][0]["completion_percentage"] == 50.0
    assert report["quiz_accuracy"] == {
        "attempts": 3, "correct": 1, "percentage": 33.3,
    }
    assert report["assessment_performance"]["percentage"] == 50.0
    assert report["learning_streak"] == 3
    assert report["time_spent_seconds"] == 2400
    assert report["daily_goal_percentage"] == 100
    assert report["practical_activities_attempted"] == 4
    assert report["practical_activities_completed"] == 2


def test_recommendations_use_observed_performance_and_language():
    report = build_student_analytics(_snapshot("hi"))
    kinds = {item["kind"] for item in report["recommendations"]}
    assert {"revision", "next_chapter", "easier_practice", "reinforcement"} <= kinds
    revision = next(
        item for item in report["recommendations"] if item["kind"] == "revision"
    )
    assert revision["title"].startswith("दोहराएँ:")


def test_recommendations_offer_stretch_only_after_strong_results():
    report = {
        **build_student_analytics(_snapshot()),
        "quiz_accuracy": {"attempts": 10, "correct": 9, "percentage": 90},
        "assessment_performance": {
            "attempts": 4, "correct": 4, "percentage": 100,
        },
        "concepts_requiring_revision": [],
        "weak_skills": [],
        "practical_activities_attempted": 1,
    }
    recommendations = recommend_learning(report)
    assert any(item["kind"] == "stretch" for item in recommendations)
    assert not any(item["kind"] == "easier_practice" for item in recommendations)


def test_missing_assessment_or_quiz_data_does_not_invent_accuracy():
    snapshot = _snapshot()
    snapshot.update({
        "quiz_attempts": 0,
        "quiz_correct": 0,
        "assessment_attempts": 0,
        "assessment_correct": 0,
        "knowledge_check_attempts": 0,
        "knowledge_check_correct": 0,
    })
    report = build_student_analytics(snapshot)
    assert report["quiz_accuracy"]["percentage"] is None
    assert report["assessment_performance"]["percentage"] is None


def test_database_analytics_tracks_one_student_and_excludes_other_students():
    database = Database(":memory:")
    student_a = database.create_student("Asha", 1)
    student_b = database.create_student("Ravi", 1)
    lesson = next(
        lesson for lesson in database.study_courses(1)["math"].lessons
        if lesson.id == "m03"
    )
    source = database.lesson_source(1, "math", lesson.id, "en")
    concept_id = f"{source.chapter_id}:concept:1"
    try:
        database.record_lesson_open(student_a, "math", lesson.id, 1)
        database.complete_lesson(student_a, "math", lesson.id, 1)
        database.record_attempt(
            student_a, "quiz_math", "gravity_equal_fall", "question-1", True
        )
        database.record_attempt(
            student_b, "quiz_math", "gravity_equal_fall", "question-2", False
        )
        database.record_chapter_evidence(
            student_a, 1, "math", lesson.id, "learn", "learn:one"
        )
        database.record_chapter_evidence(
            student_a, 1, "math", lesson.id, "practice", "practice:one"
        )
        database.link_practical_lab(
            1, "math", lesson.id, concept_id, "math.counting"
        )
        database.record_virtual_lab_progress(
            student_a, source.chapter_id, concept_id, "math.counting",
            "easy", True, True,
        )
        database.record_learning_time(
            student_a, 120, "study", "math", lesson.id, 1
        )

        report_a = database.student_analytics(student_a)
        report_b = database.student_analytics(student_b)
        assert report_a["chapters_opened"] == 1
        assert report_a["chapters_completed"] == 1
        assert report_a["concepts_learned"] == 1
        assert report_a["practical_activities_attempted"] == 1
        assert report_a["practical_activities_completed"] == 1
        assert report_a["quiz_accuracy"]["percentage"] == 100
        assert report_a["time_spent_seconds"] == 120
        assert report_a["today_time_seconds"] == 120
        assert report_a["recent_activities"]

        assert report_b["chapters_opened"] == 0
        assert report_b["concepts_learned"] == 0
        assert report_b["quiz_accuracy"]["percentage"] == 0
        assert report_b["time_spent_seconds"] == 0
        assert report_b["practical_activities_attempted"] == 0
        assert report_b["learning_streak"] == 1
    finally:
        database.close()


def test_parent_pin_is_salted_scoped_and_rate_limited():
    database = Database(":memory:")
    student_a = database.create_student("Asha", 1)
    student_b = database.create_student("Ravi", 1)
    try:
        database.set_parent_pin(student_a, "2468")
        database.set_parent_pin(student_b, "1357")
        assert database.verify_parent_pin(student_a, "2468")
        assert not database.verify_parent_pin(student_b, "2468")
        assert not database.verify_parent_pin(student_a, "0000")
        with pytest.raises(PermissionError):
            database.set_parent_pin(student_a, "9876", current_pin="0000")
        with pytest.raises(ValueError, match="4 to 12 digits"):
            database.set_parent_pin(student_a, "12x4")
        assert not database.verify_parent_pin(student_a, None)
        for _ in range(5):
            assert not database.verify_parent_pin(student_a, "0000")
        assert not database.verify_parent_pin(student_a, "2468")
        database._conn.execute(
            "UPDATE parent_dashboard_access SET locked_until = '2000-01-01T00:00:00+00:00' "
            "WHERE student_id = ?",
            (student_a,),
        )
        assert database.verify_parent_pin(student_a, "2468")
    finally:
        database.close()


def test_analytics_events_goals_and_parent_access_survive_database_restart(tmp_path):
    database_path = tmp_path / "analytics.sqlite3"
    database = Database(database_path)
    student_id = database.create_student("Asha", 1)
    database.set_parent_pin(student_id, "2468")
    database.set_learning_goal(student_id, 35)
    database.record_learning_time(
        student_id, 90, "reader", "math", "m03", 1
    )
    database.close()

    reopened = Database(database_path)
    try:
        assert reopened.verify_parent_pin(student_id, "2468")
        assert reopened.learning_goal_minutes(student_id) == 35
        report = reopened.student_analytics(student_id)
        assert report["time_spent_seconds"] == 90
        assert report["today_time_seconds"] == 90
        assert report["daily_goal_minutes"] == 35
    finally:
        reopened.close()
