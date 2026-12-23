import sqlite3
from datetime import datetime, timedelta

import pytest
from bescientific.db import Database
from bescientific.content import EXPERIMENTS, QUIZ_QUESTIONS, SKILLS, SUBJECTS, pick_question
from bescientific.i18n import STRINGS, t


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


def test_student_validation(db):
    with pytest.raises(ValueError):
        db.create_student("  ", 3)
    with pytest.raises(ValueError):
        db.create_student("Asha", 9)
    sid = db.create_student("Asha", 4, "hi")
    assert db.get_student(sid)["lang"] == "hi"


def test_record_attempt_updates_bkt_and_counts(db):
    sid = db.create_student("Ravi", 5)
    p0, n0 = db.get_mastery(sid, "friction")
    assert n0 == 0 and p0 == SKILLS["friction"].params.p_init
    out = db.record_attempt(sid, "friction", "friction", "friction_q1", True)
    assert out["p_after"] > p0 and out["attempts"] == 1
    out2 = db.record_attempt(sid, "friction", "friction", "friction_q2", False)
    assert out2["p_after"] < out["p_after"] and out2["attempts"] == 2
    assert db.get_mastery(sid, "friction") == (pytest.approx(out2["p_after"]), 2)


def test_repeated_wrong_answers_trigger_remediation(db):
    sid = db.create_student("Meena", 3)
    last = None
    for _ in range(4):
        last = db.record_attempt(sid, "bounce", "elasticity", "bounce_q1", False)
    assert last["action"] == "remediate"


def test_unsynced_queue_and_mark_synced(db):
    sid = db.create_student("Ravi", 5)
    db.record_attempt(sid, "gravity", "gravity_equal_fall", "gravity_q1", True)
    assert db.pending_counts() == 4          # student + event + mastery + analytics activity
    batch = db.unsynced_batch()
    assert len(batch["events"]) == 1 and len(batch["mastery"]) == 1
    db.mark_synced(batch)
    assert db.pending_counts() == 0


def test_mastery_changed_after_read_stays_unsynced(db):
    sid = db.create_student("Ravi", 5)
    db.record_attempt(sid, "gravity", "gravity_equal_fall", "gravity_q1", True)
    batch = db.unsynced_batch()
    db._conn.execute("UPDATE mastery SET updated_at='2099-01-01T00:00:00+00:00'")  # simulate a newer attempt
    db.mark_synced(batch)
    assert db.pending_counts() == 1          # the newer mastery row is still waiting


def test_class_summary(db):
    a = db.create_student("A", 4)
    b = db.create_student("B", 4)
    for _ in range(3):
        db.record_attempt(a, "gravity", "gravity_equal_fall", "gravity_q1", True)
        db.record_attempt(b, "gravity", "gravity_equal_fall", "gravity_q1", False)
    s = {r["name"]: r for r in db.class_summary()}
    assert s["A"]["avg"] > s["B"]["avg"] and s["B"]["weakest"] == "gravity_equal_fall"


def test_device_id_is_stable(db):
    assert db.device_id() == db.device_id()


def test_study_progress_tracks_recent_lessons_goal_and_daily_streak(db):
    student_id = db.create_student("Asha", 4)
    other_student_id = db.create_student("Ravi", 4)

    db.record_lesson_open(student_id, "math", "m01")
    assert db.recent_lessons(student_id)[0]["lesson_id"] == "m01"
    assert db.completed_lessons_today(student_id) == 0
    assert db.learning_streak(student_id) == 0

    db.complete_lesson(student_id, "math", "m01")
    db.record_lesson_open(student_id, "math", "m01")
    assert db.recent_lessons(student_id)[0]["status"] == "completed"
    assert db.completed_lessons_today(student_id) == 1
    assert db.learning_streak(student_id) == 1
    assert db.completed_lessons_today(other_student_id) == 0

    yesterday = (
        datetime.now().astimezone().date() - timedelta(days=1)
    ).isoformat()
    db._conn.execute(
        "INSERT INTO learning_days(student_id, learning_date) VALUES (?, ?)",
        (student_id, yesterday),
    )
    assert db.learning_streak(student_id) == 2


def test_bookmarks_and_reader_pages_persist_in_sqlite(tmp_path):
    path = tmp_path / "reader.db"
    db = Database(path)
    student_id = db.create_student("Asha", 6)
    db.record_book_open(student_id, "science", 6)
    db.record_lesson_open(student_id, "science", "s06-01", 6)
    db.save_reader_state(student_id, "science", "s06-01", 6, 2, bookmarked=True)
    assert db.reader_state(student_id, "science", "s06-01", 6) == {
        "last_page": 2, "bookmarked": True}
    assert db.last_reading_location(student_id)["lesson_id"] == "s06-01"
    assert db.recent_books(student_id)[0]["course_id"] == "science"
    db.close()

    reopened = Database(path)
    assert reopened.reader_state(student_id, "science", "s06-01", 6) == {
        "last_page": 2, "bookmarked": True}
    assert reopened.bookmarked_lessons(student_id, "science", 6) == {"s06-01"}
    reopened.close()


def test_study_progress_class_migration_preserves_existing_rows(tmp_path):
    path = tmp_path / "older-progress.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE students (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
        "class_level INTEGER NOT NULL, lang TEXT NOT NULL DEFAULT 'en', "
        "created_at TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute(
        "CREATE TABLE study_progress (student_id TEXT NOT NULL, course_id TEXT NOT NULL, "
        "lesson_id TEXT NOT NULL, status TEXT NOT NULL, last_opened_at TEXT NOT NULL, "
        "completed_at TEXT, PRIMARY KEY(student_id, course_id, lesson_id))"
    )
    conn.execute("INSERT INTO students VALUES ('student-1', 'Asha', 4, 'en', '2026-01-01', 0)")
    conn.execute(
        "INSERT INTO study_progress VALUES ('student-1', 'math', 'm01', 'completed', "
        "'2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    db = Database(path)
    row = db._conn.execute(
        "SELECT class_level, status FROM study_progress "
        "WHERE student_id='student-1' AND lesson_id='m01'"
    ).fetchone()
    assert row["class_level"] == 1
    assert row["status"] == "completed"
    db.close()


def test_hindi_study_content_is_available_for_every_class(db):
    from bescientific.study_materials import CLASS_1_STUDY_COURSES
    from bescientific.study_materials_class2 import CLASS_2_STUDY_COURSES
    from bescientific.study_materials_class3 import CLASS_3_STUDY_COURSES
    from bescientific.study_materials_class4 import CLASS_4_STUDY_COURSES
    from bescientific.study_materials_class5 import CLASS_5_STUDY_COURSES
    from bescientific.study_materials_class6 import CLASS_6_STUDY_COURSES

    source_catalogs = (
        CLASS_1_STUDY_COURSES, CLASS_2_STUDY_COURSES, CLASS_3_STUDY_COURSES,
        CLASS_4_STUDY_COURSES, CLASS_5_STUDY_COURSES, CLASS_6_STUDY_COURSES,
    )
    for class_level, source_courses in enumerate(source_catalogs, start=1):
        localized_courses = db.hindi_study_courses(class_level)
        assert set(localized_courses) == set(source_courses)
        for course_id, source_course in source_courses.items():
            localized_course = localized_courses[course_id]
            assert localized_course.title_hi == source_course.title_hi
            assert localized_course.book_hi == source_course.book_hi
            assert len(localized_course.lessons) == len(source_course.lessons)
            for localized, source in zip(localized_course.lessons, source_course.lessons):
                assert localized.id == source.id
                assert localized.chapter_hi == source.chapter_hi
                assert localized.hi == source.hi


def test_hindi_study_content_persists_in_sqlite(tmp_path):
    path = tmp_path / "hindi-study.db"
    db = Database(path)
    original = db.hindi_study_courses(6)["science"].lessons[0].hi
    db.close()

    reopened = Database(path)
    assert reopened.hindi_study_courses(6)["science"].lessons[0].hi == original
    assert reopened._conn.execute(
        "SELECT COUNT(*) FROM curriculum_chapters").fetchone()[0] == 322
    assert reopened._conn.execute(
        "SELECT COUNT(*) FROM curriculum_chapter_translations").fetchone()[0] == 644
    assert reopened._conn.execute(
        "SELECT COUNT(*) FROM curriculum_lesson_sections").fetchone()[0] == 3220
    reopened.close()


def test_legacy_hindi_content_migrates_without_rewriting_source_rows(tmp_path):
    from bescientific.study_materials import CLASS_1_STUDY_COURSES

    path = tmp_path / "legacy-hindi.db"
    source_course = CLASS_1_STUDY_COURSES["math"]
    source_lesson = source_course.lessons[0]
    conn = sqlite3.connect(path)
    conn.executescript(
        """CREATE TABLE hindi_study_courses (
               class_level INTEGER, course_id TEXT, title_hi TEXT, book_hi TEXT,
               source_url_hi TEXT, PRIMARY KEY(class_level, course_id));
           CREATE TABLE hindi_study_lessons (
               class_level INTEGER, course_id TEXT, lesson_id TEXT, chapter_hi TEXT,
               focus_hi TEXT, learn_hi TEXT, activity_hi TEXT, check_hi TEXT,
               answer_hi TEXT, PRIMARY KEY(class_level, course_id, lesson_id));"""
    )
    conn.execute(
        "INSERT INTO hindi_study_courses VALUES (?, ?, ?, ?, ?)",
        (1, "math", "गणित", "गणित की पुस्तक", source_course.source_url),
    )
    conn.execute(
        "INSERT INTO hindi_study_lessons VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (1, "math", source_lesson.id, "पुराना अध्याय", "पुराना परिचय",
         "पुराना सिद्धांत", "पुरानी गतिविधि", "पुरानी जाँच", "पुराना उत्तर"),
    )
    conn.commit()
    conn.close()

    db = Database(path)
    migrated = db.study_courses(1)["math"]
    assert migrated.lessons[0].chapter_hi == "पुराना अध्याय"
    assert migrated.lessons[0].hi.focus == "पुराना परिचय"
    assert db._conn.execute(
        "SELECT chapter_hi FROM hindi_study_lessons"
    ).fetchone()[0] == "पुराना अध्याय"
    assert db._conn.execute(
        "SELECT COUNT(*) FROM curriculum_chapters"
    ).fetchone()[0] == 322
    db.close()


def test_curriculum_seed_is_idempotent_and_preserves_learning_progress(tmp_path):
    from bescientific.study_materials import CLASS_1_STUDY_COURSES

    path = tmp_path / "seeded-curriculum.db"
    lesson_id = CLASS_1_STUDY_COURSES["math"].lessons[0].id
    db = Database(path)
    student_id = db.create_student("Asha", 1)
    db.save_reader_state(
        student_id, "math", lesson_id, 1, 2, bookmarked=True
    )
    original_chapters = db._conn.execute(
        "SELECT COUNT(*) FROM curriculum_chapters"
    ).fetchone()[0]
    db.close()

    reopened = Database(path)
    row = reopened._conn.execute(
        """SELECT chapter_id, completion_percentage, last_read_section
           FROM study_progress WHERE student_id = ? AND lesson_id = ?""",
        (student_id, lesson_id),
    ).fetchone()
    assert row["chapter_id"] == f"class-1-math-{lesson_id}"
    assert row["completion_percentage"] == 75
    assert row["last_read_section"] == "activity"
    assert reopened.reader_state(
        student_id, "math", lesson_id, 1
    ) == {"last_page": 2, "bookmarked": True}
    assert reopened._conn.execute(
        "SELECT COUNT(*) FROM curriculum_chapters"
    ).fetchone()[0] == original_chapters
    assert reopened.book_progress(student_id, "math", 1)["completion_percentage"] > 0
    reopened.close()


def test_virtual_activities_are_loaded_from_active_curriculum_database(db):
    from bescientific.study_materials import CLASS_1_STUDY_COURSES

    lesson = CLASS_1_STUDY_COURSES["math"].lessons[0]
    activity, objects = db.virtual_activity(1, "math", lesson.id)
    assert activity.prompt_en and activity.prompt_hi
    assert len(activity.choices) == len(objects)
    assert 0 <= activity.answer_index < len(activity.choices)


def test_every_catalogue_string_exists_in_both_languages():
    keys = set()
    for sk in SKILLS.values():
        keys |= {sk.name_key, sk.hint_key, sk.explain_key}
    for sub in SUBJECTS.values():
        keys |= {sub.name_key, sub.desc_key}
    for e in EXPERIMENTS.values():
        keys |= {e.module_key, e.title_key, e.desc_key}
        for q in e.questions:
            keys |= {q.text_key, *q.option_keys}
            assert 0 <= q.correct < len(q.option_keys)
    for q in QUIZ_QUESTIONS:
        keys |= {q.text_key, *q.option_keys}
        assert 0 <= q.correct < len(q.option_keys)
        assert q.skill_id in SKILLS
    for k in keys:
        assert k in STRINGS, k
        assert STRINGS[k].get("en") and STRINGS[k].get("hi"), k
    assert pick_question(EXPERIMENTS["gravity"], 4).id == "gravity_q2"      # rotation wraps
    assert t("hello", "hi", name="Asha").startswith("नमस्ते")
    assert t("missing_key") == "missing_key"
