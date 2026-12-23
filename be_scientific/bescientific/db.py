"""Offline-first local store (SQLite).

All learning data is written here first. Rows carry a `synced` flag; the sync
client uploads unsynced rows later and marks them. Event ids are UUIDs so the
server can accept the same event twice without double counting.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import json

from . import bkt
from .content import SKILLS
from .game import (
    BADGE_CONSISTENT_LEARNER,
    BADGE_CURIOUS_EXPLORER,
    BADGE_EXPERIMENT_CHAMPION,
    BADGE_MATH_MASTER,
    BADGE_READING_STAR,
    BADGE_SCIENCE_DETECTIVE,
    CHAPTER_QUEST_BONUS,
    CHAPTER_TASK_REWARDS,
    QUEST_TASKS,
    new_badges,
)
from .i18n import t

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS students (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, class_level INTEGER NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en', created_at TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(id),
    experiment_id TEXT NOT NULL, skill_id TEXT NOT NULL, question_id TEXT NOT NULL,
    correct INTEGER NOT NULL, hint_used INTEGER NOT NULL DEFAULT 0,
    p_before REAL NOT NULL, p_after REAL NOT NULL, ts TEXT NOT NULL,
    synced INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS mastery (
    student_id TEXT NOT NULL REFERENCES students(id), skill_id TEXT NOT NULL,
    p_known REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
    synced INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (student_id, skill_id));
CREATE INDEX IF NOT EXISTS idx_events_unsynced ON events(synced);
CREATE TABLE IF NOT EXISTS student_stats (
    student_id TEXT PRIMARY KEY REFERENCES students(id),
    xp INTEGER NOT NULL DEFAULT 0,
    coins INTEGER NOT NULL DEFAULT 0,
    streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    badges TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    synced INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS curriculum_releases (
    version_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    source_manifest TEXT NOT NULL,
    created_at TEXT NOT NULL,
    official_edition_verified INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS curriculum_classes (
    class_id TEXT PRIMARY KEY,
    class_number INTEGER NOT NULL UNIQUE CHECK (class_number BETWEEN 1 AND 6),
    curriculum_version TEXT NOT NULL REFERENCES curriculum_releases(version_id));
CREATE TABLE IF NOT EXISTS curriculum_subjects (
    subject_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS curriculum_subject_translations (
    subject_id TEXT NOT NULL REFERENCES curriculum_subjects(subject_id),
    content_version TEXT NOT NULL REFERENCES curriculum_releases(version_id),
    language TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    subject_name TEXT NOT NULL,
    description TEXT,
    PRIMARY KEY (subject_id, content_version, language));
CREATE TABLE IF NOT EXISTS curriculum_books (
    book_id TEXT NOT NULL,
    content_version TEXT NOT NULL REFERENCES curriculum_releases(version_id),
    class_id TEXT NOT NULL REFERENCES curriculum_classes(class_id),
    subject_id TEXT NOT NULL REFERENCES curriculum_subjects(subject_id),
    official_book_reference TEXT,
    cover_asset TEXT,
    edition TEXT,
    academic_year TEXT,
    expected_chapter_count INTEGER NOT NULL CHECK (expected_chapter_count >= 0),
    reference_status TEXT NOT NULL DEFAULT 'needs_review',
    PRIMARY KEY (book_id, content_version),
    UNIQUE (class_id, subject_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_book_translations (
    book_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    book_title TEXT NOT NULL,
    official_book_reference TEXT,
    PRIMARY KEY (book_id, content_version, language),
    FOREIGN KEY (book_id, content_version)
        REFERENCES curriculum_books(book_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_chapters (
    chapter_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    book_id TEXT NOT NULL,
    chapter_number INTEGER NOT NULL CHECK (chapter_number > 0),
    source_lesson_id TEXT NOT NULL,
    learning_objectives TEXT NOT NULL,
    estimated_duration INTEGER,
    difficulty_level TEXT,
    verification_status TEXT NOT NULL DEFAULT 'needs_review',
    PRIMARY KEY (chapter_id, content_version),
    UNIQUE (book_id, content_version, chapter_number),
    UNIQUE (book_id, content_version, source_lesson_id),
    FOREIGN KEY (book_id, content_version)
        REFERENCES curriculum_books(book_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_chapter_translations (
    chapter_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    chapter_title TEXT NOT NULL,
    PRIMARY KEY (chapter_id, content_version, language),
    FOREIGN KEY (chapter_id, content_version)
        REFERENCES curriculum_chapters(chapter_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_lesson_sections (
    section_id TEXT NOT NULL,
    chapter_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    section_type TEXT NOT NULL CHECK (section_type IN (
        'introduction', 'theory', 'concept_explanation', 'real_life_example',
        'illustration', 'activity', 'experiment', 'quiz', 'revision', 'assessment')),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    sequence_number INTEGER NOT NULL CHECK (sequence_number > 0),
    PRIMARY KEY (section_id, content_version),
    UNIQUE (chapter_id, content_version, language, sequence_number),
    FOREIGN KEY (chapter_id, content_version)
        REFERENCES curriculum_chapters(chapter_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_chapter_assets (
    asset_id TEXT NOT NULL,
    chapter_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    asset_type TEXT NOT NULL CHECK (asset_type IN ('image', 'diagram')),
    asset_path TEXT NOT NULL,
    caption TEXT,
    alt_text TEXT NOT NULL,
    sequence_number INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (asset_id, content_version),
    FOREIGN KEY (chapter_id, content_version)
        REFERENCES curriculum_chapters(chapter_id, content_version));
CREATE TABLE IF NOT EXISTS curriculum_chapter_activities (
    activity_id TEXT NOT NULL,
    chapter_id TEXT NOT NULL,
    content_version TEXT NOT NULL,
    source_activity_id TEXT NOT NULL,
    activity_type TEXT NOT NULL,
    activity_data TEXT NOT NULL,
    sequence_number INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (activity_id, content_version),
    FOREIGN KEY (chapter_id, content_version)
        REFERENCES curriculum_chapters(chapter_id, content_version));
CREATE TABLE IF NOT EXISTS study_progress (
    student_id TEXT NOT NULL REFERENCES students(id),
    class_level INTEGER NOT NULL DEFAULT 1,
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    chapter_id TEXT,
    status TEXT NOT NULL DEFAULT 'started'
        CHECK (status IN ('started', 'completed')),
    completion_percentage REAL NOT NULL DEFAULT 0
        CHECK (completion_percentage BETWEEN 0 AND 100),
    last_read_section TEXT,
    last_opened_at TEXT NOT NULL,
    completed_at TEXT,
    PRIMARY KEY (student_id, course_id, lesson_id));
CREATE INDEX IF NOT EXISTS idx_study_progress_recent
    ON study_progress(student_id, last_opened_at);
CREATE TABLE IF NOT EXISTS chapter_quest_tasks (
    student_id TEXT NOT NULL REFERENCES students(id),
    chapter_id TEXT NOT NULL,
    task_key TEXT NOT NULL CHECK (task_key IN (
        'read', 'learn', 'practice', 'knowledge_check', 'assessment')),
    completed_at TEXT,
    evidence_id TEXT,
    PRIMARY KEY (student_id, chapter_id, task_key));
CREATE TABLE IF NOT EXISTS learning_evidence (
    student_id TEXT NOT NULL REFERENCES students(id),
    evidence_id TEXT NOT NULL,
    chapter_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    evidence_type TEXT NOT NULL CHECK (evidence_type IN (
        'read', 'learn', 'practice', 'knowledge_check', 'assessment')),
    correct INTEGER CHECK (correct IN (0, 1)),
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (student_id, evidence_id));
CREATE INDEX IF NOT EXISTS idx_learning_evidence_concept
    ON learning_evidence(student_id, concept_id, evidence_type);
CREATE TABLE IF NOT EXISTS concept_mastery (
    student_id TEXT NOT NULL REFERENCES students(id),
    chapter_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN (
        'not_started', 'learning', 'practiced', 'understood', 'mastered')),
    evidence_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (student_id, concept_id));
CREATE TABLE IF NOT EXISTS reward_transactions (
    transaction_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(id),
    idempotency_key TEXT NOT NULL,
    reward_type TEXT NOT NULL,
    xp INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    coins INTEGER NOT NULL DEFAULT 0 CHECK (coins >= 0),
    details TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    synced INTEGER NOT NULL DEFAULT 0,
    UNIQUE (student_id, idempotency_key));
CREATE INDEX IF NOT EXISTS idx_reward_transactions_recent
    ON reward_transactions(student_id, created_at);
CREATE TABLE IF NOT EXISTS daily_challenges (
    student_id TEXT NOT NULL REFERENCES students(id),
    challenge_date TEXT NOT NULL,
    challenge_id TEXT NOT NULL,
    class_level INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    task_key TEXT NOT NULL CHECK (task_key IN ('read', 'learn', 'practice')),
    completed_at TEXT,
    PRIMARY KEY (student_id, challenge_date));
CREATE TABLE IF NOT EXISTS learning_days (
    student_id TEXT NOT NULL REFERENCES students(id),
    learning_date TEXT NOT NULL,
    PRIMARY KEY (student_id, learning_date));
CREATE TABLE IF NOT EXISTS book_reading_state (
    student_id TEXT NOT NULL REFERENCES students(id),
    class_level INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL DEFAULT '',
    last_page INTEGER NOT NULL DEFAULT 0,
    bookmarked INTEGER NOT NULL DEFAULT 0,
    last_opened_at TEXT NOT NULL,
    PRIMARY KEY (student_id, class_level, course_id, lesson_id));
CREATE INDEX IF NOT EXISTS idx_book_reading_recent
    ON book_reading_state(student_id, lesson_id, last_opened_at);
CREATE TABLE IF NOT EXISTS practical_lab_links (
    chapter_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    class_level INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (chapter_id, concept_id, activity_id));
CREATE TABLE IF NOT EXISTS virtual_lab_progress (
    student_id TEXT NOT NULL REFERENCES students(id),
    chapter_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    best_level TEXT NOT NULL DEFAULT '',
    last_result TEXT NOT NULL DEFAULT 'incomplete'
        CHECK (last_result IN ('correct', 'incorrect', 'incomplete')),
    last_attempt_at TEXT NOT NULL,
    completed_at TEXT,
    PRIMARY KEY (student_id, chapter_id, concept_id, activity_id));
CREATE TABLE IF NOT EXISTS learning_activity_events (
    id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(id),
    activity_type TEXT NOT NULL,
    class_level INTEGER,
    course_id TEXT,
    lesson_id TEXT,
    chapter_id TEXT,
    concept_id TEXT,
    activity_id TEXT,
    duration_seconds INTEGER NOT NULL DEFAULT 0 CHECK (duration_seconds >= 0),
    result TEXT CHECK (result IN ('correct', 'incorrect', 'incomplete') OR result IS NULL),
    occurred_at TEXT NOT NULL,
    synced INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_activity_events_student_time
    ON learning_activity_events(student_id, occurred_at);
CREATE TABLE IF NOT EXISTS learning_goals (
    student_id TEXT PRIMARY KEY REFERENCES students(id),
    daily_minutes INTEGER NOT NULL DEFAULT 20
        CHECK (daily_minutes BETWEEN 5 AND 180),
    updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parent_dashboard_access (
    student_id TEXT PRIMARY KEY REFERENCES students(id),
    salt TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _local_now() -> datetime:
    return datetime.now().astimezone()


class Database:
    def __init__(self, path: str | Path = ":memory:", seed_curriculum: bool = True):
        self.path = str(path)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        with self._tx():
            self._conn.executescript(SCHEMA)
            self._ensure_study_progress_class()
            self._ensure_stats_table()
            if seed_curriculum:
                self._seed_curriculum_catalog()

    @contextmanager
    def _tx(self):
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def close(self) -> None:
        self._conn.close()

    def _ensure_stats_table(self) -> None:
        # SCHEMA already creates it on fresh DBs; this is a no-op safety net.
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS student_stats ("
            "student_id TEXT PRIMARY KEY REFERENCES students(id), "
            "xp INTEGER NOT NULL DEFAULT 0, coins INTEGER NOT NULL DEFAULT 0, "
            "streak INTEGER NOT NULL DEFAULT 0, best_streak INTEGER NOT NULL DEFAULT 0, "
            "badges TEXT NOT NULL DEFAULT '[]', updated_at TEXT NOT NULL, "
            "synced INTEGER NOT NULL DEFAULT 0)")

    def _ensure_study_progress_class(self) -> None:
        columns = {
            row["name"] for row in self._conn.execute("PRAGMA table_info(study_progress)")
        }
        migrations = (
            ("class_level", "INTEGER NOT NULL DEFAULT 1"),
            ("chapter_id", "TEXT"),
            ("completion_percentage", "REAL NOT NULL DEFAULT 0"),
            ("last_read_section", "TEXT"),
        )
        for column, definition in migrations:
            if column not in columns:
                self._conn.execute(
                    f"ALTER TABLE study_progress ADD COLUMN {column} {definition}"
                )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_study_progress_chapter "
            "ON study_progress(student_id, chapter_id)"
        )

    def _study_course_catalogs(self) -> dict:
        from .study_materials import CLASS_1_STUDY_COURSES
        from .study_materials_class2 import CLASS_2_STUDY_COURSES
        from .study_materials_class3 import CLASS_3_STUDY_COURSES
        from .study_materials_class4 import CLASS_4_STUDY_COURSES
        from .study_materials_class5 import CLASS_5_STUDY_COURSES
        from .study_materials_class6 import CLASS_6_STUDY_COURSES

        return {
            1: CLASS_1_STUDY_COURSES,
            2: CLASS_2_STUDY_COURSES,
            3: CLASS_3_STUDY_COURSES,
            4: CLASS_4_STUDY_COURSES,
            5: CLASS_5_STUDY_COURSES,
            6: CLASS_6_STUDY_COURSES,
        }

    @staticmethod
    def _chapter_id(class_level: int, course_id: str, lesson_id: str) -> str:
        return f"class-{class_level}-{course_id}-{lesson_id}"

    def _table_exists(self, table_name: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        ).fetchone() is not None

    def _legacy_hindi_study_courses(self, class_level: int) -> dict:
        """Read the pre-normalized Hindi catalog without changing legacy rows."""
        if not (self._table_exists("hindi_study_courses")
                and self._table_exists("hindi_study_lessons")):
            return {}

        from .study_materials import LessonText, StudyCourse, StudyLesson

        source_courses = self._study_course_catalogs().get(class_level, {})
        course_rows = self._conn.execute(
            """SELECT course_id, title_hi, book_hi, source_url_hi
               FROM hindi_study_courses WHERE class_level = ?""",
            (class_level,),
        ).fetchall()
        lesson_rows = self._conn.execute(
            """SELECT course_id, lesson_id, chapter_hi, focus_hi, learn_hi,
                      activity_hi, check_hi, answer_hi
               FROM hindi_study_lessons WHERE class_level = ?""",
            (class_level,),
        ).fetchall()
        course_metadata = {row["course_id"]: row for row in course_rows}
        localized = {(row["course_id"], row["lesson_id"]): row
                     for row in lesson_rows}
        unknown_courses = set(course_metadata) - set(source_courses)
        if unknown_courses:
            raise ValueError(
                f"Legacy Hindi content references unknown courses for class "
                f"{class_level}: {sorted(unknown_courses)}"
            )

        result = {}
        for course_id, course in source_courses.items():
            metadata = course_metadata.get(course_id)
            lessons = []
            for lesson in course.lessons:
                row = localized.get((course_id, lesson.id))
                lessons.append(StudyLesson(
                    id=lesson.id,
                    chapter_en=lesson.chapter_en,
                    chapter_hi=row["chapter_hi"] if row else lesson.chapter_hi,
                    en=lesson.en,
                    hi=LessonText(
                        focus=row["focus_hi"] if row else lesson.hi.focus,
                        learn=row["learn_hi"] if row else lesson.hi.learn,
                        activity=row["activity_hi"] if row else lesson.hi.activity,
                        check=row["check_hi"] if row else lesson.hi.check,
                        answer=row["answer_hi"] if row else lesson.hi.answer,
                    ),
                ))
            result[course_id] = StudyCourse(
                id=course.id,
                title_en=course.title_en,
                title_hi=metadata["title_hi"] if metadata else course.title_hi,
                book_en=course.book_en,
                book_hi=metadata["book_hi"] if metadata else course.book_hi,
                source_url=course.source_url,
                lessons=tuple(lessons),
                source_url_hi=(metadata["source_url_hi"]
                               if metadata else course.source_url_hi),
            )
        return result

    def _seed_curriculum_catalog(self) -> None:
        """Import the existing original guides into the versioned SQLite catalog."""
        from .virtual_activities import (
            VIRTUAL_ACTIVITIES_BY_CLASS,
            VIRTUAL_OBJECTS_BY_CLASS,
        )

        version = "bundled-original-v1"
        catalogs = self._study_course_catalogs()
        legacy_hindi = {
            class_level: self._legacy_hindi_study_courses(class_level)
            for class_level in catalogs
        }
        source_manifest = json.dumps({
            "source": "Existing bundled bilingual StudyCourse catalogs",
            "ncert_edition_mapping": "unverified",
            "content_rights": "Original learning guides; NCERT links are references only",
        }, ensure_ascii=False, sort_keys=True)
        section_labels = {
            "en": ("Introduction", "Learn", "Try it", "Quick check", "Answer"),
            "hi": ("परिचय", "सीखें", "करके देखें", "जाँचें", "उत्तर"),
        }
        section_types = (
            "introduction", "theory", "activity", "quiz", "assessment"
        )
        with self._tx() as c:
            c.execute(
                """INSERT OR IGNORE INTO curriculum_releases
                   (version_id, description, source_manifest, created_at,
                    official_edition_verified)
                   VALUES (?, ?, ?, ?, 0)""",
                (version, "Bundled original bilingual learning guides",
                 source_manifest, _now()),
            )
            for class_level, courses in catalogs.items():
                class_id = f"class-{class_level}"
                c.execute(
                    """INSERT OR IGNORE INTO curriculum_classes
                       (class_id, class_number, curriculum_version)
                       VALUES (?, ?, ?)""",
                    (class_id, class_level, version),
                )
                for course_id, source_course in courses.items():
                    course = legacy_hindi[class_level].get(course_id, source_course)
                    book_id = f"{class_id}-{course_id}"
                    c.execute(
                        "INSERT OR IGNORE INTO curriculum_subjects(subject_id) "
                        "VALUES (?)",
                        (course_id,),
                    )
                    for language, subject_name in (
                        ("en", course.title_en), ("hi", course.title_hi)
                    ):
                        c.execute(
                            """INSERT OR IGNORE INTO curriculum_subject_translations
                               (subject_id, content_version, language, subject_name)
                               VALUES (?, ?, ?, ?)""",
                            (course_id, version, language, subject_name),
                        )
                    c.execute(
                        """INSERT OR IGNORE INTO curriculum_books
                           (book_id, content_version, class_id, subject_id,
                            official_book_reference, expected_chapter_count,
                            reference_status)
                           VALUES (?, ?, ?, ?, ?, ?, 'needs_review')""",
                        (book_id, version, class_id, course_id,
                         source_course.source_url, len(course.lessons)),
                    )
                    for language, title, reference in (
                        ("en", course.book_en, source_course.source_url),
                        ("hi", course.book_hi,
                         course.source_url_hi or source_course.source_url),
                    ):
                        c.execute(
                            """INSERT OR IGNORE INTO curriculum_book_translations
                               (book_id, content_version, language, book_title,
                                official_book_reference)
                               VALUES (?, ?, ?, ?, ?)""",
                            (book_id, version, language, title, reference),
                        )

                    activity_catalog = VIRTUAL_ACTIVITIES_BY_CLASS[class_level]
                    object_catalog = VIRTUAL_OBJECTS_BY_CLASS[class_level]
                    for chapter_number, lesson in enumerate(course.lessons, 1):
                        chapter_id = self._chapter_id(
                            class_level, course_id, lesson.id
                        )
                        objectives = json.dumps({
                            "en": [lesson.en.focus],
                            "hi": [lesson.hi.focus],
                        }, ensure_ascii=False)
                        c.execute(
                            """INSERT OR IGNORE INTO curriculum_chapters
                               (chapter_id, content_version, book_id, chapter_number,
                                source_lesson_id, learning_objectives,
                                verification_status)
                               VALUES (?, ?, ?, ?, ?, ?,
                                       'original_guide_edition_unverified')""",
                            (chapter_id, version, book_id, chapter_number,
                             lesson.id, objectives),
                        )
                        for language, title in (
                            ("en", lesson.chapter_en), ("hi", lesson.chapter_hi)
                        ):
                            c.execute(
                                """INSERT OR IGNORE INTO curriculum_chapter_translations
                                   (chapter_id, content_version, language, chapter_title)
                                   VALUES (?, ?, ?, ?)""",
                                (chapter_id, version, language, title),
                            )
                            text = lesson.en if language == "en" else lesson.hi
                            contents = (
                                text.focus, text.learn, text.activity,
                                text.check, text.answer,
                            )
                            for sequence, (section_type, label, content) in enumerate(
                                zip(section_types, section_labels[language], contents),
                                1,
                            ):
                                section_id = (
                                    f"{chapter_id}-{section_type}-{language}"
                                )
                                c.execute(
                                    """INSERT OR IGNORE INTO curriculum_lesson_sections
                                       (section_id, chapter_id, content_version,
                                        language, section_type, title, content,
                                        sequence_number)
                                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                    (section_id, chapter_id, version, language,
                                     section_type, label, content, sequence),
                                )

                        activity = activity_catalog.get(lesson.id)
                        objects = object_catalog.get(lesson.id)
                        if activity is not None and objects is not None:
                            if len(objects) != len(activity.choices):
                                raise ValueError(
                                    f"Virtual activity object mismatch for {lesson.id}"
                                )
                            activity_data = json.dumps({
                                "prompt_en": activity.prompt_en,
                                "prompt_hi": activity.prompt_hi,
                                "choices": activity.choices,
                                "answer_index": activity.answer_index,
                                "objects": objects,
                            }, ensure_ascii=False)
                            c.execute(
                                """INSERT OR IGNORE INTO curriculum_chapter_activities
                                   (activity_id, chapter_id, content_version,
                                    source_activity_id, activity_type, activity_data)
                                   VALUES (?, ?, ?, ?, 'interactive_choice', ?)""",
                                (f"{chapter_id}-activity", chapter_id, version,
                                 lesson.id, activity_data),
                            )

            self._backfill_progress_chapter_ids(c)

    def _backfill_progress_chapter_ids(self, connection) -> None:
        rows = connection.execute(
            """SELECT student_id, class_level, course_id, lesson_id
               FROM study_progress WHERE chapter_id IS NULL"""
        ).fetchall()
        for row in rows:
            chapter_id = self._chapter_id(
                row["class_level"], row["course_id"], row["lesson_id"]
            )
            exists = connection.execute(
                """SELECT 1 FROM curriculum_chapters ch
                   JOIN curriculum_books b
                     ON b.book_id = ch.book_id
                    AND b.content_version = ch.content_version
                   WHERE ch.chapter_id = ? AND b.class_id = ? LIMIT 1""",
                (chapter_id, f"class-{row['class_level']}"),
            ).fetchone()
            if exists:
                connection.execute(
                    """UPDATE study_progress SET chapter_id = ?
                       WHERE student_id = ? AND class_level = ?
                         AND course_id = ? AND lesson_id = ?""",
                    (chapter_id, row["student_id"], row["class_level"],
                     row["course_id"], row["lesson_id"]),
                )

    def curriculum_version(self, class_level: int) -> str | None:
        row = self._conn.execute(
            "SELECT curriculum_version FROM curriculum_classes WHERE class_number = ?",
            (class_level,),
        ).fetchone()
        return row["curriculum_version"] if row else None

    def activate_curriculum_version(self, class_level: int, version: str) -> None:
        with self._tx() as c:
            release = c.execute(
                "SELECT 1 FROM curriculum_releases WHERE version_id = ?",
                (version,),
            ).fetchone()
            if release is None:
                raise ValueError(f"Unknown curriculum version: {version}")
            books = c.execute(
                """SELECT COUNT(*) AS count FROM curriculum_books b
                   JOIN curriculum_classes cl ON cl.class_id = b.class_id
                   WHERE cl.class_number = ? AND b.content_version = ?""",
                (class_level, version),
            ).fetchone()["count"]
            if not books:
                raise ValueError(
                    f"Curriculum version {version} has no books for class {class_level}"
                )
            c.execute(
                """UPDATE curriculum_classes SET curriculum_version = ?
                   WHERE class_number = ?""",
                (version, class_level),
            )
            if c.execute("SELECT changes()").fetchone()[0] == 0:
                raise ValueError(f"Unknown class: {class_level}")

    def study_courses(self, class_level: int) -> dict:
        """Return the active bilingual class catalog from normalized SQLite data."""
        from .study_materials import LessonText, StudyCourse, StudyLesson

        version = self.curriculum_version(class_level)
        if version is None:
            return {}
        books = self._conn.execute(
            """SELECT b.book_id, b.subject_id
               FROM curriculum_books b
               JOIN curriculum_classes cl ON cl.class_id = b.class_id
               WHERE cl.class_number = ? AND b.content_version = ?
               ORDER BY b.rowid""",
            (class_level, version),
        ).fetchall()
        result = {}
        for book in books:
            subject_texts = {
                row["language"]: row["subject_name"]
                for row in self._conn.execute(
                    """SELECT language, subject_name
                       FROM curriculum_subject_translations
                       WHERE subject_id = ? AND content_version = ?""",
                    (book["subject_id"], version),
                ).fetchall()
            }
            book_texts = {
                row["language"]: row
                for row in self._conn.execute(
                    """SELECT language, book_title, official_book_reference
                       FROM curriculum_book_translations
                       WHERE book_id = ? AND content_version = ?""",
                    (book["book_id"], version),
                ).fetchall()
            }
            if set(subject_texts) != {"en", "hi"} or set(book_texts) != {"en", "hi"}:
                raise ValueError(f"Missing book or subject translation: {book['book_id']}")

            chapters = self._conn.execute(
                """SELECT ch.chapter_id, ch.source_lesson_id,
                          en.chapter_title AS title_en,
                          hi.chapter_title AS title_hi
                   FROM curriculum_chapters ch
                   LEFT JOIN curriculum_chapter_translations en
                     ON en.chapter_id = ch.chapter_id
                    AND en.content_version = ch.content_version
                    AND en.language = 'en'
                   LEFT JOIN curriculum_chapter_translations hi
                     ON hi.chapter_id = ch.chapter_id
                    AND hi.content_version = ch.content_version
                    AND hi.language = 'hi'
                   WHERE ch.book_id = ? AND ch.content_version = ?
                   ORDER BY ch.chapter_number""",
                (book["book_id"], version),
            ).fetchall()
            lessons = []
            for chapter in chapters:
                if not chapter["title_en"] or not chapter["title_hi"]:
                    raise ValueError(
                        f"Missing chapter translation: {chapter['chapter_id']}"
                    )
                language_texts = {}
                for language in ("en", "hi"):
                    section_rows = self._conn.execute(
                        """SELECT section_type, content
                           FROM curriculum_lesson_sections
                           WHERE chapter_id = ? AND content_version = ?
                             AND language = ?""",
                        (chapter["chapter_id"], version, language),
                    ).fetchall()
                    sections = {row["section_type"]: row["content"]
                                for row in section_rows}
                    required = (
                        "introduction", "theory", "activity", "quiz", "assessment"
                    )
                    if any(not sections.get(section) for section in required):
                        raise ValueError(
                            f"Missing lesson section for {chapter['chapter_id']} "
                            f"({language})"
                        )
                    language_texts[language] = LessonText(
                        focus=sections["introduction"],
                        learn=sections["theory"],
                        activity=sections["activity"],
                        check=sections["quiz"],
                        answer=sections["assessment"],
                    )
                lessons.append(StudyLesson(
                    id=chapter["source_lesson_id"],
                    chapter_en=chapter["title_en"],
                    chapter_hi=chapter["title_hi"],
                    en=language_texts["en"],
                    hi=language_texts["hi"],
                ))

            result[book["subject_id"]] = StudyCourse(
                id=book["subject_id"],
                title_en=subject_texts["en"],
                title_hi=subject_texts["hi"],
                book_en=book_texts["en"]["book_title"],
                book_hi=book_texts["hi"]["book_title"],
                source_url=book_texts["en"]["official_book_reference"] or "",
                source_url_hi=book_texts["hi"]["official_book_reference"],
                lessons=tuple(lessons),
            )
        return result

    def hindi_study_courses(self, class_level: int) -> dict:
        """Compatibility alias; both languages now come from the same catalog."""
        return self.study_courses(class_level)

    def virtual_activity(self, class_level: int, course_id: str, lesson_id: str):
        """Return the active chapter's persisted virtual activity and object IDs."""
        from .virtual_activities import VirtualActivity

        row = self._conn.execute(
            """SELECT a.activity_data FROM curriculum_chapter_activities a
               JOIN curriculum_chapters ch
                 ON ch.chapter_id = a.chapter_id
                AND ch.content_version = a.content_version
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE cl.class_number = ? AND b.subject_id = ?
                 AND ch.source_lesson_id = ? LIMIT 1""",
            (class_level, course_id, lesson_id),
        ).fetchone()
        if row is None:
            return None
        data = json.loads(row["activity_data"])
        if not isinstance(data, dict):
            raise ValueError(f"Invalid virtual activity data for {lesson_id}")
        choices = data.get("choices")
        objects = data.get("objects")
        answer_index = data.get("answer_index")
        if not isinstance(choices, list) or not isinstance(objects, list):
            raise ValueError(f"Invalid virtual activity data for {lesson_id}")
        if len(choices) < 2 or any(
            not isinstance(choice, list) or len(choice) != 2
            or any(not isinstance(text, str) or not text.strip()
                   for text in choice)
            for choice in choices
        ):
            raise ValueError(f"Invalid virtual activity data for {lesson_id}")
        prompt_en = data.get("prompt_en")
        prompt_hi = data.get("prompt_hi")
        if (len(choices) != len(objects)
                or not all(isinstance(item, str) and item for item in objects)
                or not isinstance(prompt_en, str) or not prompt_en.strip()
                or not isinstance(prompt_hi, str) or not prompt_hi.strip()
                or not isinstance(answer_index, int) or isinstance(answer_index, bool)
                or not 0 <= answer_index < len(choices)):
            raise ValueError(f"Invalid virtual activity data for {lesson_id}")
        activity = VirtualActivity(
            prompt_en=prompt_en,
            prompt_hi=prompt_hi,
            choices=tuple(tuple(choice) for choice in choices),
            answer_index=answer_index,
        )
        return activity, tuple(objects)

    def link_practical_lab(
        self, class_level: int, course_id: str, lesson_id: str,
        concept_id: str, activity_id: str,
    ) -> None:
        """Attach a catalogued simulation to an active lesson concept."""
        from .labs.practical import get_lab

        chapter_id = self._active_chapter_id(
            self._conn, class_level, course_id, lesson_id
        )
        if chapter_id is None:
            raise ValueError("Cannot link a lab to a chapter outside the active curriculum.")
        if concept_id != f"{chapter_id}:concept:1":
            raise ValueError("Concept ID does not belong to the selected chapter.")
        config = get_lab(activity_id)
        expected_subjects = {
            "math": {"mathematics"},
            "science": {"science"},
            "world": {"science", "social_studies"},
            "english": {"language"},
            "hindi": {"language"},
        }
        if config.subject not in expected_subjects.get(course_id, set()):
            raise ValueError("Lab subject does not match the selected lesson.")
        with self._tx() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO practical_lab_links
                   (chapter_id, concept_id, class_level, course_id, lesson_id,
                    activity_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (chapter_id, concept_id, class_level, course_id, lesson_id,
                 activity_id, _now()),
            )

    def practical_labs_for_chapter(
        self, class_level: int, course_id: str, lesson_id: str,
    ) -> list[dict]:
        chapter_id = self._active_chapter_id(
            self._conn, class_level, course_id, lesson_id
        )
        if chapter_id is None:
            return []
        return [
            dict(row)
            for row in self._conn.execute(
                """SELECT chapter_id, concept_id, activity_id
                   FROM practical_lab_links
                   WHERE chapter_id = ? AND class_level = ?
                     AND course_id = ? AND lesson_id = ?
                   ORDER BY activity_id""",
                (chapter_id, class_level, course_id, lesson_id),
            )
        ]

    def record_virtual_lab_progress(
        self, student_id: str, chapter_id: str, concept_id: str,
        activity_id: str, level_id: str, correct: bool | None,
        completed: bool,
    ) -> dict:
        """Persist each offline attempt and keep completion across replays."""
        from .labs.practical import get_lab

        config = get_lab(activity_id)
        level_ranks = {
            level.level_id: index for index, level in enumerate(config.levels)
        }
        if level_id not in level_ranks:
            raise ValueError(f"Unknown level {level_id!r} for {activity_id}")
        if completed and correct is not True:
            raise ValueError("Only a correct result can complete a virtual lab.")
        result = "correct" if correct is True else (
            "incorrect" if correct is False else "incomplete"
        )
        with self._tx() as connection:
            linked = connection.execute(
                """SELECT 1 FROM practical_lab_links
                   WHERE chapter_id = ? AND concept_id = ? AND activity_id = ?""",
                (chapter_id, concept_id, activity_id),
            ).fetchone()
            if linked is None:
                raise ValueError("Virtual lab is not linked to this chapter concept.")
            previous = connection.execute(
                """SELECT best_level FROM virtual_lab_progress
                   WHERE student_id = ? AND chapter_id = ? AND concept_id = ?
                     AND activity_id = ?""",
                (student_id, chapter_id, concept_id, activity_id),
            ).fetchone()
            best_level = level_id
            if (previous is not None
                    and level_ranks[previous["best_level"]] > level_ranks[level_id]):
                best_level = previous["best_level"]
            now = _now()
            connection.execute(
                """INSERT INTO virtual_lab_progress
                   (student_id, chapter_id, concept_id, activity_id, attempts,
                    completed, best_level, last_result, last_attempt_at, completed_at)
                   VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                   ON CONFLICT(student_id, chapter_id, concept_id, activity_id)
                   DO UPDATE SET attempts = virtual_lab_progress.attempts + 1,
                     completed = MAX(virtual_lab_progress.completed, excluded.completed),
                     best_level = excluded.best_level,
                     last_result = excluded.last_result,
                     last_attempt_at = excluded.last_attempt_at,
                     completed_at = COALESCE(
                         virtual_lab_progress.completed_at, excluded.completed_at)""",
                (student_id, chapter_id, concept_id, activity_id,
                 int(completed), best_level, result, now, now if completed else None),
            )
            self._insert_activity_event(
                connection,
                student_id,
                "practical_completed" if completed else "practical_attempted",
                chapter_id=chapter_id,
                concept_id=concept_id,
                activity_id=activity_id,
                result=result,
            )
        return self.virtual_lab_progress(
            student_id, chapter_id, concept_id, activity_id
        )

    def virtual_lab_progress(
        self, student_id: str, chapter_id: str, concept_id: str,
        activity_id: str,
    ) -> dict:
        row = self._conn.execute(
            """SELECT attempts, completed, best_level, last_result,
                      last_attempt_at, completed_at
               FROM virtual_lab_progress
               WHERE student_id = ? AND chapter_id = ? AND concept_id = ?
                 AND activity_id = ?""",
            (student_id, chapter_id, concept_id, activity_id),
        ).fetchone()
        return dict(row) if row is not None else {
            "attempts": 0, "completed": 0, "best_level": "",
            "last_result": "incomplete", "last_attempt_at": None,
            "completed_at": None,
        }

    def lesson_source(
        self, class_level: int, course_id: str, lesson_id: str, language: str
    ):
        """Load a lesson's structured source sections from the active release."""
        from .lesson_engine import LessonSection, StructuredLesson

        if language not in {"en", "hi"}:
            raise ValueError(f"Unsupported lesson language: {language}")
        version = self.curriculum_version(class_level)
        if version is None:
            return None
        row = self._conn.execute(
            """SELECT ch.chapter_id, ch.learning_objectives, ch.difficulty_level,
                      tr.chapter_title
               FROM curriculum_chapters ch
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               JOIN curriculum_chapter_translations tr
                 ON tr.chapter_id = ch.chapter_id
                AND tr.content_version = ch.content_version
                AND tr.language = ?
               WHERE cl.class_number = ? AND b.subject_id = ?
                 AND ch.source_lesson_id = ? LIMIT 1""",
            (language, class_level, course_id, lesson_id),
        ).fetchone()
        if row is None:
            return None
        try:
            objectives_by_language = json.loads(row["learning_objectives"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"Invalid learning objectives for {row['chapter_id']}"
            ) from exc
        if not isinstance(objectives_by_language, dict):
            raise ValueError(
                f"Invalid learning objectives for {row['chapter_id']}"
            )
        objectives = objectives_by_language.get(language)
        if not isinstance(objectives, list) or not all(
            isinstance(item, str) for item in objectives
        ):
            raise ValueError(
                f"Missing {language} learning objectives for {row['chapter_id']}"
            )
        sections = tuple(
            LessonSection(
                section_type=section["section_type"],
                title=section["title"],
                content=section["content"],
                sequence_number=section["sequence_number"],
            )
            for section in self._conn.execute(
                """SELECT section_type, title, content, sequence_number
                   FROM curriculum_lesson_sections
                   WHERE chapter_id = ? AND content_version = ? AND language = ?
                   ORDER BY sequence_number""",
                (row["chapter_id"], version, language),
            ).fetchall()
        )
        return StructuredLesson(
            chapter_id=row["chapter_id"],
            lesson_id=lesson_id,
            title=row["chapter_title"],
            language=language,
            learning_objectives=tuple(objectives),
            sections=sections,
            difficulty_level=row["difficulty_level"],
        )

    # ---------------------------------------------------------------- device
    def device_id(self) -> str:
        row = self._conn.execute("SELECT value FROM meta WHERE key='device_id'").fetchone()
        if row:
            return row["value"]
        did = str(uuid.uuid4())
        with self._tx() as c:
            c.execute("INSERT INTO meta(key,value) VALUES('device_id',?)", (did,))
        return did

    # -------------------------------------------------------------- students
    def create_student(self, name: str, class_level: int, lang: str = "en") -> str:
        name = name.strip()
        if not name:
            raise ValueError("name required")
        if not 1 <= int(class_level) <= 6:
            raise ValueError("class_level must be 1-6")
        sid = str(uuid.uuid4())
        with self._tx() as c:
            c.execute("INSERT INTO students(id,name,class_level,lang,created_at) VALUES(?,?,?,?,?)",
                      (sid, name, int(class_level), lang, _now()))
            c.execute("INSERT INTO student_stats(student_id,xp,coins,streak,best_streak,badges,updated_at) "
                      "VALUES(?,0,0,0,0,'[]',?)", (sid, _now()))
            c.execute(
                "INSERT INTO learning_goals(student_id,daily_minutes,updated_at) "
                "VALUES(?,20,?)",
                (sid, _now()),
            )
        return sid

    def get_student(self, student_id: str) -> dict | None:
        row = self._conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        return dict(row) if row else None

    def list_students(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute("SELECT * FROM students ORDER BY name")]

    @staticmethod
    def _parent_pin_hash(pin: str, salt: bytes) -> str:
        return hashlib.scrypt(
            pin.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32
        ).hex()

    def parent_pin_configured(self, student_id: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM parent_dashboard_access WHERE student_id = ?",
            (student_id,),
        ).fetchone() is not None

    def set_parent_pin(
        self, student_id: str, pin: str, current_pin: str | None = None,
    ) -> None:
        if (not isinstance(pin, str) or not pin.isdigit()
                or not 4 <= len(pin) <= 12):
            raise ValueError("Parent PIN must contain 4 to 12 digits.")
        if self.get_student(student_id) is None:
            raise ValueError("Student does not exist.")
        if self.parent_pin_configured(student_id):
            if current_pin is None or not self.verify_parent_pin(
                student_id, current_pin
            ):
                raise PermissionError("The current parent PIN is not valid.")
        salt = secrets.token_bytes(16)
        digest = self._parent_pin_hash(pin, salt)
        with self._tx() as connection:
            connection.execute(
                """INSERT INTO parent_dashboard_access
                   (student_id, salt, pin_hash, failed_attempts, locked_until)
                   VALUES (?, ?, ?, 0, NULL)
                   ON CONFLICT(student_id) DO UPDATE SET
                     salt = excluded.salt,
                     pin_hash = excluded.pin_hash,
                     failed_attempts = 0,
                     locked_until = NULL""",
                (student_id, salt.hex(), digest),
            )

    def verify_parent_pin(self, student_id: str, pin: str) -> bool:
        row = self._conn.execute(
            """SELECT salt, pin_hash, failed_attempts, locked_until
               FROM parent_dashboard_access WHERE student_id = ?""",
            (student_id,),
        ).fetchone()
        if row is None:
            return False
        if not isinstance(pin, str):
            pin = ""
        now = datetime.now(timezone.utc)
        if row["locked_until"]:
            locked_until = datetime.fromisoformat(row["locked_until"])
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=timezone.utc)
            if locked_until > now:
                return False
        salt = bytes.fromhex(row["salt"])
        candidate = self._parent_pin_hash(pin, salt)
        correct = hmac.compare_digest(candidate, row["pin_hash"])
        with self._tx() as connection:
            if correct:
                connection.execute(
                    """UPDATE parent_dashboard_access
                       SET failed_attempts = 0, locked_until = NULL
                       WHERE student_id = ?""",
                    (student_id,),
                )
            else:
                failed_attempts = row["failed_attempts"] + 1
                locked_until_value = (
                    (now + timedelta(seconds=60)).isoformat()
                    if failed_attempts >= 5 else None
                )
                connection.execute(
                    """UPDATE parent_dashboard_access
                       SET failed_attempts = ?, locked_until = ?
                       WHERE student_id = ?""",
                    (failed_attempts, locked_until_value, student_id),
                )
        return correct

    def set_learning_goal(self, student_id: str, daily_minutes: int) -> None:
        if (isinstance(daily_minutes, bool) or not isinstance(daily_minutes, int)
                or not 5 <= daily_minutes <= 180):
            raise ValueError("Daily learning goal must be between 5 and 180 minutes.")
        if self.get_student(student_id) is None:
            raise ValueError("Student does not exist.")
        with self._tx() as connection:
            connection.execute(
                """INSERT INTO learning_goals(student_id, daily_minutes, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(student_id) DO UPDATE SET
                     daily_minutes = excluded.daily_minutes,
                     updated_at = excluded.updated_at""",
                (student_id, daily_minutes, _now()),
            )

    def learning_goal_minutes(self, student_id: str) -> int:
        row = self._conn.execute(
            "SELECT daily_minutes FROM learning_goals WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        return row["daily_minutes"] if row else 20

    def set_student_lang(self, student_id: str, lang: str) -> None:
        with self._tx() as c:
            c.execute("UPDATE students SET lang=?, synced=0 WHERE id=?", (lang, student_id))

    # -------------------------------------------------------------- mastery
    def get_mastery(self, student_id: str, skill_id: str) -> tuple[float, int]:
        """Return (p_known, attempts); the skill's prior if there are no attempts yet."""
        row = self._conn.execute("SELECT p_known, attempts FROM mastery WHERE student_id=? AND skill_id=?",
                                 (student_id, skill_id)).fetchone()
        if row:
            return row["p_known"], row["attempts"]
        return SKILLS[skill_id].params.p_init, 0

    def all_mastery(self, student_id: str) -> dict[str, tuple[float, int]]:
        return {sk: self.get_mastery(student_id, sk) for sk in SKILLS}

    # -------------------------------------------------------------- study progress
    @staticmethod
    def _active_chapter_id(connection, class_level: int, course_id: str,
                           lesson_id: str) -> str | None:
        row = connection.execute(
            """SELECT ch.chapter_id FROM curriculum_chapters ch
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE cl.class_number = ? AND b.subject_id = ?
                 AND ch.source_lesson_id = ? LIMIT 1""",
            (class_level, course_id, lesson_id),
        ).fetchone()
        return row["chapter_id"] if row else None

    @staticmethod
    def _insert_activity_event(
        connection,
        student_id: str,
        activity_type: str,
        class_level: int | None = None,
        course_id: str | None = None,
        lesson_id: str | None = None,
        chapter_id: str | None = None,
        concept_id: str | None = None,
        activity_id: str | None = None,
        duration_seconds: int = 0,
        result: str | None = None,
    ) -> None:
        if activity_type not in {
            "chapter_opened", "chapter_completed", "quiz_answered",
            "chapter_read", "chapter_learned", "chapter_practice",
            "chapter_knowledge_check", "chapter_assessment",
            "practical_attempted", "practical_completed", "learning_time",
        }:
            raise ValueError(f"Unknown learning activity type: {activity_type}")
        if result not in {None, "correct", "incorrect", "incomplete"}:
            raise ValueError("Invalid learning activity result.")
        if (isinstance(duration_seconds, bool)
                or not isinstance(duration_seconds, int) or duration_seconds < 0):
            raise ValueError("Learning duration must be a non-negative integer.")
        occurred_at = _local_now()
        connection.execute(
            """INSERT INTO learning_activity_events
               (id, student_id, activity_type, class_level, course_id, lesson_id,
                chapter_id, concept_id, activity_id, duration_seconds, result,
                occurred_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), student_id, activity_type, class_level,
             course_id, lesson_id, chapter_id, concept_id, activity_id,
             duration_seconds, result, occurred_at.isoformat(timespec="seconds")),
        )
        if activity_type != "chapter_opened":
            connection.execute(
                """INSERT OR IGNORE INTO learning_days(student_id, learning_date)
                   VALUES (?, ?)""",
                (student_id, occurred_at.date().isoformat()),
            )

    def record_learning_time(
        self, student_id: str, duration_seconds: int, screen: str,
        course_id: str | None = None, lesson_id: str | None = None,
        class_level: int | None = None, activity_id: str | None = None,
    ) -> None:
        if (isinstance(duration_seconds, bool)
                or not isinstance(duration_seconds, int)
                or not 1 <= duration_seconds <= 1800):
            raise ValueError("Learning time segment must be from 1 to 1800 seconds.")
        chapter_id = None
        if course_id is not None and lesson_id is not None and class_level is not None:
            chapter_id = self._active_chapter_id(
                self._conn, class_level, course_id, lesson_id
            )
        with self._tx() as connection:
            self._insert_activity_event(
                connection,
                student_id,
                "learning_time",
                class_level=class_level,
                course_id=course_id,
                lesson_id=lesson_id,
                chapter_id=chapter_id,
                activity_id=activity_id or f"screen:{screen}",
                duration_seconds=duration_seconds,
            )

    def record_practical_attempt(
        self, student_id: str, class_level: int, course_id: str,
        lesson_id: str, activity_id: str, correct: bool | None,
    ) -> None:
        if correct is not None and not isinstance(correct, bool):
            raise ValueError("Practical result must be true, false, or None.")
        chapter_id = self._active_chapter_id(
            self._conn, class_level, course_id, lesson_id
        )
        if chapter_id is None:
            raise ValueError("Practical activity is outside the active curriculum.")
        with self._tx() as connection:
            self._insert_activity_event(
                connection,
                student_id,
                "practical_attempted",
                class_level,
                course_id,
                lesson_id,
                chapter_id,
                activity_id=activity_id,
                result=("correct" if correct is True else
                        "incorrect" if correct is False else "incomplete"),
            )

    def record_lesson_open(
        self, student_id: str, course_id: str, lesson_id: str, class_level: int = 1
    ) -> None:
        now = _local_now().isoformat(timespec="seconds")
        with self._tx() as c:
            chapter_id = self._active_chapter_id(
                c, class_level, course_id, lesson_id
            )
            c.execute(
                "INSERT INTO study_progress "
                "(student_id, class_level, course_id, lesson_id, chapter_id, "
                "status, last_opened_at) "
                "VALUES (?, ?, ?, ?, ?, 'started', ?) "
                "ON CONFLICT(student_id, course_id, lesson_id) DO UPDATE SET "
                "class_level=excluded.class_level, chapter_id=excluded.chapter_id, "
                "last_opened_at=excluded.last_opened_at",
                (student_id, class_level, course_id, lesson_id, chapter_id, now),
            )
            self._insert_activity_event(
                c, student_id, "chapter_opened", class_level, course_id,
                lesson_id, chapter_id,
            )

    def complete_lesson(
        self, student_id: str, course_id: str, lesson_id: str, class_level: int = 1
    ) -> None:
        now = _local_now()
        timestamp = now.isoformat(timespec="seconds")
        with self._tx() as c:
            chapter_id = self._active_chapter_id(
                c, class_level, course_id, lesson_id
            )
            previous = c.execute(
                """SELECT status FROM study_progress
                   WHERE student_id = ? AND course_id = ? AND lesson_id = ?""",
                (student_id, course_id, lesson_id),
            ).fetchone()
            c.execute(
                "INSERT INTO study_progress "
                "(student_id, class_level, course_id, lesson_id, chapter_id, status, "
                "completion_percentage, last_read_section, last_opened_at, completed_at) "
                "VALUES (?, ?, ?, ?, ?, 'completed', 100, 'assessment', ?, ?) "
                "ON CONFLICT(student_id, course_id, lesson_id) DO UPDATE SET "
                "class_level=excluded.class_level, chapter_id=excluded.chapter_id, "
                "status='completed', completion_percentage=100, "
                "last_read_section='assessment', "
                "last_opened_at=excluded.last_opened_at, "
                "completed_at=excluded.completed_at",
                (student_id, class_level, course_id, lesson_id, chapter_id,
                 timestamp, timestamp),
            )
            c.execute(
                "INSERT OR IGNORE INTO learning_days(student_id, learning_date) VALUES (?, ?)",
                (student_id, now.date().isoformat()),
            )
            if previous is None or previous["status"] != "completed":
                self._insert_activity_event(
                    c, student_id, "chapter_completed", class_level,
                    course_id, lesson_id, chapter_id,
                )

    def recent_lessons(self, student_id: str, limit: int = 3) -> list[dict]:
        rows = self._conn.execute(
            "SELECT class_level, course_id, lesson_id, status, last_opened_at "
            "FROM study_progress WHERE student_id=? "
            "ORDER BY last_opened_at DESC LIMIT ?",
            (student_id, max(0, limit)),
        ).fetchall()
        return [dict(row) for row in rows]

    def lesson_statuses(
        self, student_id: str, course_id: str, class_level: int | None = None
    ) -> dict[str, str]:
        if class_level is None:
            rows = self._conn.execute(
                "SELECT lesson_id, status FROM study_progress "
                "WHERE student_id=? AND course_id=?",
                (student_id, course_id),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT lesson_id, status FROM study_progress "
                "WHERE student_id=? AND course_id=? AND class_level=?",
                (student_id, course_id, class_level),
            ).fetchall()
        return {row["lesson_id"]: row["status"] for row in rows}

    def book_progress(self, student_id: str, course_id: str, class_level: int) -> dict:
        row = self._conn.execute(
            """SELECT COUNT(*) AS opened,
                      SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed,
                      COALESCE(SUM(completion_percentage), 0) AS completion_total
               FROM study_progress
               WHERE student_id=? AND course_id=? AND class_level=?""",
            (student_id, course_id, class_level),
        ).fetchone()
        expected = self._conn.execute(
            """SELECT b.expected_chapter_count
               FROM curriculum_books b
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE cl.class_number = ? AND b.subject_id = ? LIMIT 1""",
            (class_level, course_id),
        ).fetchone()
        chapter_count = expected["expected_chapter_count"] if expected else 0
        percentage = (
            min(100, row["completion_total"] / chapter_count)
            if chapter_count else 0
        )
        return {
            "opened": row["opened"],
            "completed": row["completed"] or 0,
            "completion_percentage": percentage,
        }

    def record_book_open(self, student_id: str, course_id: str, class_level: int) -> None:
        now = _local_now().isoformat(timespec="seconds")
        with self._tx() as c:
            c.execute(
                "INSERT INTO book_reading_state "
                "(student_id, class_level, course_id, lesson_id, last_opened_at) "
                "VALUES (?, ?, ?, '', ?) "
                "ON CONFLICT(student_id, class_level, course_id, lesson_id) "
                "DO UPDATE SET last_opened_at=excluded.last_opened_at",
                (student_id, class_level, course_id, now),
            )

    def recent_books(self, student_id: str, limit: int = 3) -> list[dict]:
        rows = self._conn.execute(
            "SELECT class_level, course_id, last_opened_at "
            "FROM book_reading_state WHERE student_id=? AND lesson_id='' "
            "ORDER BY last_opened_at DESC LIMIT ?",
            (student_id, max(0, limit)),
        ).fetchall()
        return [dict(row) for row in rows]

    def reader_state(
        self, student_id: str, course_id: str, lesson_id: str, class_level: int
    ) -> dict:
        row = self._conn.execute(
            "SELECT last_page, bookmarked FROM book_reading_state "
            "WHERE student_id=? AND class_level=? AND course_id=? AND lesson_id=?",
            (student_id, class_level, course_id, lesson_id),
        ).fetchone()
        if row is None:
            return {"last_page": 0, "bookmarked": False}
        return {"last_page": row["last_page"], "bookmarked": bool(row["bookmarked"])}

    def save_reader_state(
        self,
        student_id: str,
        course_id: str,
        lesson_id: str,
        class_level: int,
        page: int,
        bookmarked: bool | None = None,
    ) -> None:
        state = self.reader_state(student_id, course_id, lesson_id, class_level)
        now = _local_now().isoformat(timespec="seconds")
        bookmark_value = state["bookmarked"] if bookmarked is None else bool(bookmarked)
        section_by_page = ("introduction", "theory", "activity", "quiz")
        page_index = max(0, int(page))
        section = section_by_page[min(page_index, len(section_by_page) - 1)]
        chapter_id = self._active_chapter_id(
            self._conn, class_level, course_id, lesson_id
        )
        with self._tx() as c:
            c.execute(
                "INSERT INTO book_reading_state "
                "(student_id, class_level, course_id, lesson_id, last_page, bookmarked, last_opened_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(student_id, class_level, course_id, lesson_id) "
                "DO UPDATE SET last_page=excluded.last_page, "
                "bookmarked=excluded.bookmarked, last_opened_at=excluded.last_opened_at",
                (student_id, class_level, course_id, lesson_id, page_index,
                 int(bookmark_value), now),
            )
            if chapter_id is not None:
                c.execute(
                    """INSERT INTO study_progress
                       (student_id, class_level, course_id, lesson_id, chapter_id,
                        status, completion_percentage, last_read_section,
                        last_opened_at)
                       VALUES (?, ?, ?, ?, ?, 'started', ?, ?, ?)
                       ON CONFLICT(student_id, course_id, lesson_id) DO UPDATE SET
                       class_level=excluded.class_level,
                       chapter_id=excluded.chapter_id,
                       completion_percentage=MAX(
                           study_progress.completion_percentage,
                           excluded.completion_percentage),
                       last_read_section=excluded.last_read_section,
                       last_opened_at=excluded.last_opened_at""",
                    (student_id, class_level, course_id, lesson_id, chapter_id,
                     min(100, (page_index + 1) * 25), section, now),
                )

    def bookmarked_lessons(
        self, student_id: str, course_id: str, class_level: int
    ) -> set[str]:
        return {
            row["lesson_id"]
            for row in self._conn.execute(
                "SELECT lesson_id FROM book_reading_state "
                "WHERE student_id=? AND class_level=? AND course_id=? "
                "AND lesson_id != '' AND bookmarked=1",
                (student_id, class_level, course_id),
            )
        }

    def last_reading_location(self, student_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT class_level, course_id, lesson_id, last_page, bookmarked, last_opened_at "
            "FROM book_reading_state WHERE student_id=? AND lesson_id != '' "
            "ORDER BY last_opened_at DESC LIMIT 1",
            (student_id,),
        ).fetchone()
        if row is None:
            return None
        location = dict(row)
        location["bookmarked"] = bool(location["bookmarked"])
        return location

    def completed_lessons_today(self, student_id: str) -> int:
        today = _local_now().date().isoformat()
        return self._conn.execute(
            "SELECT COUNT(*) FROM study_progress "
            "WHERE student_id=? AND status='completed' "
            "AND substr(completed_at, 1, 10)=?",
            (student_id, today),
        ).fetchone()[0]

    def learning_streak(self, student_id: str) -> int:
        today = _local_now().date()
        dates = {
            row["learning_date"]
            for row in self._conn.execute(
                "SELECT learning_date FROM learning_days WHERE student_id=? "
                "ORDER BY learning_date DESC",
                (student_id,),
            )
        }
        current = today if today.isoformat() in dates else today - timedelta(days=1)
        streak = 0
        while current.isoformat() in dates:
            streak += 1
            current -= timedelta(days=1)
        return streak

    def student_analytics(self, student_id: str, language: str | None = None) -> dict:
        """Return one student's offline analytics and deterministic recommendations."""
        from .analytics import build_student_analytics

        student = self.get_student(student_id)
        if student is None:
            raise ValueError("Student does not exist.")
        language = language or student["lang"]
        if language not in {"en", "hi"}:
            raise ValueError("Analytics language must be English or Hindi.")
        class_level = student["class_level"]
        chapters = []
        rows = self._conn.execute(
            """SELECT ch.chapter_id, ch.learning_objectives, ch.chapter_number,
                      ch.source_lesson_id AS lesson_id, b.subject_id AS course_id,
                      COALESCE(subject.subject_name, b.subject_id) AS subject_name,
                      COALESCE(title.chapter_title, title_en.chapter_title,
                               ch.source_lesson_id) AS chapter_title,
                      COALESCE(progress.status, 'not_started') AS status,
                      COALESCE(progress.completion_percentage, 0)
                        AS completion_percentage
               FROM curriculum_chapters ch
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               LEFT JOIN curriculum_subject_translations subject
                 ON subject.subject_id = b.subject_id
                AND subject.content_version = b.content_version
                AND subject.language = ?
               LEFT JOIN curriculum_chapter_translations title
                 ON title.chapter_id = ch.chapter_id
                AND title.content_version = ch.content_version
                AND title.language = ?
               LEFT JOIN curriculum_chapter_translations title_en
                 ON title_en.chapter_id = ch.chapter_id
                AND title_en.content_version = ch.content_version
                AND title_en.language = 'en'
               LEFT JOIN study_progress progress
                 ON progress.student_id = ?
                AND progress.class_level = ?
                AND progress.course_id = b.subject_id
                AND progress.lesson_id = ch.source_lesson_id
               WHERE cl.class_number = ?
               ORDER BY b.subject_id, ch.chapter_number""",
            (language, language, student_id, class_level, class_level),
        ).fetchall()
        for row in rows:
            item = dict(row)
            try:
                objectives_by_language = json.loads(item.pop("learning_objectives"))
            except (TypeError, json.JSONDecodeError) as error:
                raise ValueError(
                    f"Invalid learning objectives for {item['chapter_id']}"
                ) from error
            objectives = (
                objectives_by_language.get(language)
                or objectives_by_language.get("en")
            )
            if not isinstance(objectives, list):
                raise ValueError(
                    f"Missing learning objectives for {item['chapter_id']}"
                )
            item["objective"] = objectives[0] if objectives else ""
            chapters.append(item)

        concepts = []
        concept_rows = self._conn.execute(
            """SELECT mastery.concept_id, mastery.chapter_id, mastery.objective,
                      mastery.status, mastery.evidence_count,
                      ch.learning_objectives
               FROM concept_mastery mastery
               JOIN curriculum_chapters ch
                 ON ch.chapter_id = mastery.chapter_id
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE mastery.student_id = ? AND cl.class_number = ?
               ORDER BY mastery.updated_at DESC""",
            (student_id, class_level),
        ).fetchall()
        for row in concept_rows:
            item = dict(row)
            try:
                objectives_by_language = json.loads(item.pop("learning_objectives"))
            except (TypeError, json.JSONDecodeError) as error:
                raise ValueError(
                    f"Invalid learning objectives for {item['chapter_id']}"
                ) from error
            objectives = (
                objectives_by_language.get(language)
                or objectives_by_language.get("en")
            )
            concept_index = int(item["concept_id"].rsplit(":", 1)[-1]) - 1
            if not isinstance(objectives, list) or not 0 <= concept_index < len(objectives):
                raise ValueError(
                    f"Missing objective for concept {item['concept_id']}"
                )
            item["objective"] = objectives[concept_index]
            concepts.append(item)

        quiz = self._conn.execute(
            """SELECT COUNT(*) AS attempts,
                      COALESCE(SUM(correct), 0) AS correct
               FROM events WHERE student_id = ?""",
            (student_id,),
        ).fetchone()
        evidence = {
            row["evidence_type"]: dict(row)
            for row in self._conn.execute(
                """SELECT evidence_type, COUNT(*) AS attempts,
                          COALESCE(SUM(correct), 0) AS correct
                   FROM learning_evidence
                   WHERE student_id = ? AND correct IS NOT NULL
                   GROUP BY evidence_type""",
                (student_id,),
            )
        }
        lab_totals = self._conn.execute(
            """SELECT COALESCE(SUM(progress.attempts), 0) AS attempts,
                      COALESCE(SUM(progress.completed), 0) AS completed
               FROM virtual_lab_progress progress
               JOIN curriculum_chapters ch ON ch.chapter_id = progress.chapter_id
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE progress.student_id = ? AND cl.class_number = ?""",
            (student_id, class_level),
        ).fetchone()
        current_chapter_ids = {chapter["chapter_id"] for chapter in chapters}
        legacy_attempts = 0
        legacy_completions = 0
        if current_chapter_ids:
            chapter_ids = tuple(current_chapter_ids)
            placeholders = ",".join("?" for _ in chapter_ids)
            legacy_attempts = self._conn.execute(
                f"""SELECT COUNT(*) FROM learning_activity_events event
                    WHERE event.student_id = ?
                      AND event.activity_type = 'practical_attempted'
                      AND event.chapter_id IN ({placeholders})
                      AND NOT EXISTS (
                          SELECT 1 FROM virtual_lab_progress progress
                          WHERE progress.student_id = event.student_id
                            AND progress.chapter_id = event.chapter_id
                            AND progress.activity_id = event.activity_id)""",
                (student_id, *chapter_ids),
            ).fetchone()[0]
            legacy_completions = self._conn.execute(
                f"""SELECT COUNT(*) FROM chapter_quest_tasks task
                    WHERE task.student_id = ? AND task.task_key = 'practice'
                      AND task.completed_at IS NOT NULL
                      AND task.chapter_id IN ({placeholders})
                      AND NOT EXISTS (
                          SELECT 1 FROM virtual_lab_progress progress
                          WHERE progress.student_id = task.student_id
                            AND progress.chapter_id = task.chapter_id)""",
                (student_id, *chapter_ids),
            ).fetchone()[0]

        all_time = self._conn.execute(
            """SELECT COALESCE(SUM(duration_seconds), 0)
               FROM learning_activity_events
               WHERE student_id = ? AND activity_type = 'learning_time'""",
            (student_id,),
        ).fetchone()[0]
        today = _local_now().date().isoformat()
        today_time = self._conn.execute(
            """SELECT COALESCE(SUM(duration_seconds), 0)
               FROM learning_activity_events
               WHERE student_id = ? AND activity_type = 'learning_time'
                 AND substr(occurred_at, 1, 10) = ?""",
            (student_id, today),
        ).fetchone()[0]
        recent = [
            dict(row) for row in self._conn.execute(
                """SELECT activity_type, course_id, lesson_id, chapter_id,
                          activity_id, duration_seconds, result, occurred_at
                   FROM learning_activity_events
                   WHERE student_id = ? AND activity_type != 'learning_time'
                   ORDER BY occurred_at DESC LIMIT 20""",
                (student_id,),
            )
        ]
        title_by_chapter = {
            chapter["chapter_id"]: chapter["chapter_title"]
            for chapter in chapters
        }
        for activity in recent:
            activity["chapter_title"] = title_by_chapter.get(
                activity["chapter_id"], ""
            )

        weak_skills = []
        skill_rows = self._conn.execute(
            """SELECT skill_id, p_known, attempts FROM mastery
               WHERE student_id = ? AND attempts > 0
               ORDER BY p_known, attempts DESC""",
            (student_id,),
        ).fetchall()
        for row in skill_rows:
            skill = SKILLS.get(row["skill_id"])
            if skill is not None and row["p_known"] < 0.6:
                weak_skills.append({
                    "skill_id": row["skill_id"],
                    "skill_name": t(skill.name_key, language),
                    "p_known": row["p_known"],
                    "attempts": row["attempts"],
                })

        snapshot = {
            "student_name": student["name"],
            "language": language,
            "class_level": class_level,
            "chapters": chapters,
            "concepts": concepts,
            "quiz_attempts": quiz["attempts"],
            "quiz_correct": quiz["correct"],
            "assessment_attempts": evidence.get(
                "assessment", {"attempts": 0}
            )["attempts"],
            "assessment_correct": evidence.get("assessment", {"correct": 0})["correct"],
            "knowledge_check_attempts": evidence.get(
                "knowledge_check", {"attempts": 0}
            )["attempts"],
            "knowledge_check_correct": evidence.get(
                "knowledge_check", {"correct": 0}
            )["correct"],
            "practical_attempts": lab_totals["attempts"] + legacy_attempts,
            "practical_completions": lab_totals["completed"] + legacy_completions,
            "learning_streak": self.learning_streak(student_id),
            "time_spent_seconds": all_time,
            "today_time_seconds": today_time,
            "daily_goal_minutes": self.learning_goal_minutes(student_id),
            "recent_activities": recent,
            "weak_skills": weak_skills,
        }
        return build_student_analytics(snapshot)

    def _active_chapter(self, connection, class_level: int, course_id: str,
                        lesson_id: str):
        return connection.execute(
            """SELECT ch.chapter_id, ch.learning_objectives, ch.chapter_number,
                      b.book_id, b.content_version
               FROM curriculum_chapters ch
               JOIN curriculum_books b
                 ON b.book_id = ch.book_id
                AND b.content_version = ch.content_version
               JOIN curriculum_classes cl
                 ON cl.class_id = b.class_id
                AND cl.curriculum_version = b.content_version
               WHERE cl.class_number = ? AND b.subject_id = ?
                 AND ch.source_lesson_id = ? LIMIT 1""",
            (class_level, course_id, lesson_id),
        ).fetchone()

    def _ensure_quest_rows(self, connection, student_id: str, chapter_id: str) -> None:
        connection.executemany(
            """INSERT OR IGNORE INTO chapter_quest_tasks
               (student_id, chapter_id, task_key)
               VALUES (?, ?, ?)""",
            ((student_id, chapter_id, task) for task in QUEST_TASKS),
        )

    def _create_reward(
        self,
        connection,
        student_id: str,
        idempotency_key: str,
        reward_type: str,
        xp: int,
        coins: int,
        details: dict,
    ) -> bool:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO reward_transactions
               (transaction_id, student_id, idempotency_key, reward_type, xp,
                coins, details, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), student_id, idempotency_key, reward_type,
             xp, coins, json.dumps(details, ensure_ascii=False, sort_keys=True),
             _now()),
        )
        if cursor.rowcount != 1:
            return False
        connection.execute(
            """UPDATE student_stats SET xp = xp + ?, coins = coins + ?,
               updated_at = ?, synced = 0 WHERE student_id = ?""",
            (xp, coins, _now(), student_id),
        )
        return True

    def _award_learning_badges(self, connection, student_id: str,
                               course_id: str, class_level: int,
                               chapter_id: str) -> list[str]:
        earned: list[str] = []
        quest_count = connection.execute(
            """SELECT COUNT(*) FROM chapter_quest_tasks
               WHERE student_id = ? AND task_key = 'assessment'
                 AND completed_at IS NOT NULL""",
            (student_id,),
        ).fetchone()[0]
        reading_count = connection.execute(
            """SELECT COUNT(*) FROM chapter_quest_tasks
               WHERE student_id = ? AND task_key = 'read'
                 AND completed_at IS NOT NULL""",
            (student_id,),
        ).fetchone()[0]
        practice_count = connection.execute(
            """SELECT COUNT(*) FROM chapter_quest_tasks
               WHERE student_id = ? AND task_key = 'practice'
                 AND completed_at IS NOT NULL""",
            (student_id,),
        ).fetchone()[0]
        mastered = connection.execute(
            """SELECT COUNT(*) FROM concept_mastery
               WHERE student_id = ? AND status = 'mastered'
                 AND chapter_id IN (
                     SELECT ch.chapter_id FROM curriculum_chapters ch
                     JOIN curriculum_books b
                       ON b.book_id = ch.book_id
                      AND b.content_version = ch.content_version
                     JOIN curriculum_classes cl
                       ON cl.class_id = b.class_id
                      AND cl.curriculum_version = b.content_version
                     WHERE cl.class_number = ? AND b.subject_id = ?
                 )""",
            (student_id, class_level, course_id),
        ).fetchone()[0]
        streak = self.learning_streak(student_id)
        desired = []
        if quest_count >= 1:
            desired.append(BADGE_CURIOUS_EXPLORER)
        if course_id == "math" and mastered >= 3:
            desired.append(BADGE_MATH_MASTER)
        if course_id in {"science", "world"} and mastered >= 3:
            desired.append(BADGE_SCIENCE_DETECTIVE)
        if practice_count >= 5:
            desired.append(BADGE_EXPERIMENT_CHAMPION)
        if reading_count >= 5:
            desired.append(BADGE_READING_STAR)
        if streak >= 3:
            desired.append(BADGE_CONSISTENT_LEARNER)

        row = connection.execute(
            "SELECT badges FROM student_stats WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        badges = json.loads(row["badges"] or "[]") if row else []
        for badge_id in desired:
            if badge_id in badges:
                continue
            if self._create_reward(
                connection,
                student_id,
                f"badge:{badge_id}",
                "badge",
                0,
                0,
                {"badge_id": badge_id, "chapter_id": chapter_id},
            ):
                badges.append(badge_id)
                earned.append(badge_id)
        if earned:
            connection.execute(
                """UPDATE student_stats SET badges = ?, updated_at = ?, synced = 0
                   WHERE student_id = ?""",
                (json.dumps(badges), _now(), student_id),
            )
        return earned

    def record_chapter_evidence(
        self,
        student_id: str,
        class_level: int,
        course_id: str,
        lesson_id: str,
        evidence_type: str,
        evidence_id: str,
        correct: bool | None = None,
    ) -> dict:
        """Record one idempotent piece of learning evidence and its first reward."""
        if evidence_type not in QUEST_TASKS:
            raise ValueError(f"Unknown chapter evidence type: {evidence_type}")
        if not evidence_id or len(evidence_id) > 160:
            raise ValueError("Evidence ID must contain 1 to 160 characters.")
        if correct is not None and not isinstance(correct, bool):
            raise ValueError("Evidence correctness must be true, false, or None.")
        if evidence_type in {"knowledge_check", "assessment"} and correct is None:
            raise ValueError(f"{evidence_type} evidence requires an answer result.")

        result = {
            "accepted": False,
            "task_completed": False,
            "quest_completed": False,
            "reward": {"xp": 0, "coins": 0},
            "new_badges": [],
            "concepts_improved": [],
        }
        with self._tx() as connection:
            chapter = self._active_chapter(
                connection, class_level, course_id, lesson_id
            )
            if chapter is None:
                raise ValueError("Chapter is not in the active curriculum.")
            chapter_id = chapter["chapter_id"]
            try:
                objectives_by_language = json.loads(
                    chapter["learning_objectives"]
                )
            except (TypeError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"Invalid objectives for chapter {chapter_id}"
                ) from exc
            objectives = objectives_by_language.get("en")
            if (not isinstance(objectives, list) or not objectives
                    or any(not isinstance(item, str) or not item.strip()
                           for item in objectives)):
                raise ValueError(
                    f"Chapter {chapter_id} has no learning objectives."
                )
            self._ensure_quest_rows(connection, student_id, chapter_id)

            accepted = False
            for index, _objective in enumerate(objectives, 1):
                concept_id = f"{chapter_id}:concept:{index}"
                concept_evidence_id = (
                    evidence_id if len(objectives) == 1
                    else f"{evidence_id}:concept:{index}"
                )
                evidence_cursor = connection.execute(
                    """INSERT OR IGNORE INTO learning_evidence
                       (student_id, evidence_id, chapter_id, concept_id,
                        evidence_type, correct, recorded_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (student_id, concept_evidence_id, chapter_id, concept_id,
                     evidence_type, None if correct is None else int(correct),
                     _now()),
                )
                accepted = accepted or evidence_cursor.rowcount == 1
            if not accepted:
                return result
            result["accepted"] = True
            self._insert_activity_event(
                connection,
                student_id,
                {
                    "read": "chapter_read",
                    "learn": "chapter_learned",
                    "practice": "chapter_practice",
                    "knowledge_check": "chapter_knowledge_check",
                    "assessment": "chapter_assessment",
                }[evidence_type],
                class_level,
                course_id,
                lesson_id,
                chapter_id,
                f"{chapter_id}:concept:1",
                result=("correct" if correct is True else
                        "incorrect" if correct is False else None),
            )

            existing_tasks = connection.execute(
                """SELECT task_key, completed_at FROM chapter_quest_tasks
                   WHERE student_id = ? AND chapter_id = ?""",
                (student_id, chapter_id),
            ).fetchall()
            was_completed = (
                len(existing_tasks) == len(QUEST_TASKS)
                and all(row["completed_at"] for row in existing_tasks)
            )
            task_completed = False
            if correct is not False:
                task_cursor = connection.execute(
                    """UPDATE chapter_quest_tasks
                       SET completed_at = ?, evidence_id = ?
                       WHERE student_id = ? AND chapter_id = ?
                         AND task_key = ? AND completed_at IS NULL""",
                    (_now(), evidence_id, student_id, chapter_id, evidence_type),
                )
                task_completed = task_cursor.rowcount == 1
            result["task_completed"] = task_completed

            if task_completed:
                xp, coins = CHAPTER_TASK_REWARDS[evidence_type]
                result["reward"]["xp"] += xp
                result["reward"]["coins"] += coins
                self._create_reward(
                    connection,
                    student_id,
                    f"quest:{chapter_id}:{evidence_type}",
                    "chapter_task",
                    xp,
                    coins,
                    {"chapter_id": chapter_id, "task_key": evidence_type},
                )
                learning_date = _local_now().date().isoformat()
                connection.execute(
                    """INSERT OR IGNORE INTO learning_days
                       (student_id, learning_date) VALUES (?, ?)""",
                    (student_id, learning_date),
                )

            task_rows = connection.execute(
                """SELECT task_key, completed_at FROM chapter_quest_tasks
                   WHERE student_id = ? AND chapter_id = ?""",
                (student_id, chapter_id),
            ).fetchall()
            now_completed = (
                len(task_rows) == len(QUEST_TASKS)
                and all(row["completed_at"] for row in task_rows)
            )
            if now_completed and not was_completed:
                bonus_xp, bonus_coins = CHAPTER_QUEST_BONUS
                if self._create_reward(
                    connection,
                    student_id,
                    f"quest:{chapter_id}:complete",
                    "chapter_completion",
                    bonus_xp,
                    bonus_coins,
                    {"chapter_id": chapter_id},
                ):
                    result["reward"]["xp"] += bonus_xp
                    result["reward"]["coins"] += bonus_coins
                result["quest_completed"] = True

            for index, objective in enumerate(objectives, 1):
                concept_id = f"{chapter_id}:concept:{index}"
                previous = connection.execute(
                    """SELECT status FROM concept_mastery
                       WHERE student_id = ? AND concept_id = ?""",
                    (student_id, concept_id),
                ).fetchone()
                evidence_types = {
                    row["evidence_type"]: row["completed_at"]
                    for row in connection.execute(
                        """SELECT task_key AS evidence_type, completed_at
                           FROM chapter_quest_tasks
                           WHERE student_id = ? AND chapter_id = ?""",
                        (student_id, chapter_id),
                    ).fetchall()
                }
                if (evidence_types.get("assessment")
                        and evidence_types.get("knowledge_check")
                        and evidence_types.get("practice")):
                    mastery_status = "mastered"
                elif evidence_types.get("knowledge_check"):
                    mastery_status = "understood"
                elif evidence_types.get("practice"):
                    mastery_status = "practiced"
                elif evidence_types.get("read") or evidence_types.get("learn"):
                    mastery_status = "learning"
                else:
                    mastery_status = "not_started"
                evidence_count = connection.execute(
                    """SELECT COUNT(*) FROM learning_evidence
                       WHERE student_id = ? AND concept_id = ?""",
                    (student_id, concept_id),
                ).fetchone()[0]
                connection.execute(
                    """INSERT INTO concept_mastery
                       (student_id, chapter_id, concept_id, objective, status,
                        evidence_count, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(student_id, concept_id) DO UPDATE SET
                       objective = excluded.objective,
                       status = excluded.status,
                       evidence_count = excluded.evidence_count,
                       updated_at = excluded.updated_at""",
                    (student_id, chapter_id, concept_id, objective,
                     mastery_status, evidence_count, _now()),
                )
                if previous is None or previous["status"] != mastery_status:
                    result["concepts_improved"].append({
                        "concept_id": concept_id,
                        "objective": objective,
                        "status": mastery_status,
                    })

            badges = self._award_learning_badges(
                connection, student_id, course_id, class_level, chapter_id
            )
            result["new_badges"] = badges

            today = _local_now().date().isoformat()
            challenge = connection.execute(
                """SELECT challenge_id, course_id, lesson_id, task_key
                   FROM daily_challenges
                   WHERE student_id = ? AND challenge_date = ?
                     AND completed_at IS NULL""",
                (student_id, today),
            ).fetchone()
            if (task_completed and challenge is not None
                    and challenge["course_id"] == course_id
                    and challenge["lesson_id"] == lesson_id
                    and challenge["task_key"] == evidence_type):
                connection.execute(
                    """UPDATE daily_challenges SET completed_at = ?
                       WHERE student_id = ? AND challenge_date = ?
                         AND completed_at IS NULL""",
                    (_now(), student_id, today),
                )
                daily_reward = self._create_reward(
                    connection,
                    student_id,
                    f"daily:{today}",
                    "daily_challenge",
                    5,
                    1,
                    {"challenge_id": challenge["challenge_id"]},
                )
                if daily_reward:
                    result["reward"]["xp"] += 5
                    result["reward"]["coins"] += 1

        return result

    def chapter_quest(
        self, student_id: str, class_level: int, course_id: str, lesson_id: str,
        language: str = "en",
    ) -> dict:
        if language not in {"en", "hi"}:
            raise ValueError(f"Unsupported language: {language}")
        with self._tx() as connection:
            chapter = self._active_chapter(
                connection, class_level, course_id, lesson_id
            )
            if chapter is None:
                raise ValueError("Chapter is not in the active curriculum.")
            self._ensure_quest_rows(
                connection, student_id, chapter["chapter_id"]
            )
            translation = connection.execute(
                """SELECT chapter_title FROM curriculum_chapter_translations
                   WHERE chapter_id = ? AND content_version = ? AND language = ?""",
                (chapter["chapter_id"], chapter["content_version"], language),
            ).fetchone()
            tasks = connection.execute(
                """SELECT task_key, completed_at, evidence_id
                   FROM chapter_quest_tasks
                   WHERE student_id = ? AND chapter_id = ?
                   ORDER BY CASE task_key
                     WHEN 'read' THEN 1 WHEN 'learn' THEN 2
                     WHEN 'practice' THEN 3 WHEN 'knowledge_check' THEN 4
                     WHEN 'assessment' THEN 5 END""",
                (student_id, chapter["chapter_id"]),
            ).fetchall()
        completed_count = sum(task["completed_at"] is not None for task in tasks)
        return {
            "chapter_id": chapter["chapter_id"],
            "chapter_title": translation["chapter_title"] if translation else "",
            "course_id": course_id,
            "lesson_id": lesson_id,
            "completed": completed_count == len(QUEST_TASKS),
            "progress": completed_count / len(QUEST_TASKS),
            "tasks": [
                {
                    "key": task["task_key"],
                    "completed": task["completed_at"] is not None,
                    "evidence_id": task["evidence_id"],
                }
                for task in tasks
            ],
        }

    def concept_mastery_for_chapter(
        self, student_id: str, class_level: int, course_id: str, lesson_id: str,
    ) -> list[dict]:
        chapter = self._active_chapter(
            self._conn, class_level, course_id, lesson_id
        )
        if chapter is None:
            raise ValueError("Chapter is not in the active curriculum.")
        return [
            dict(row)
            for row in self._conn.execute(
                """SELECT concept_id, objective, status, evidence_count, updated_at
                   FROM concept_mastery
                   WHERE student_id = ? AND chapter_id = ?
                   ORDER BY concept_id""",
                (student_id, chapter["chapter_id"]),
            )
        ]

    def daily_challenge(self, student_id: str) -> dict:
        student = self.get_student(student_id)
        if student is None:
            raise ValueError("Unknown student.")
        today = _local_now().date().isoformat()
        row = self._conn.execute(
            """SELECT * FROM daily_challenges
               WHERE student_id = ? AND challenge_date = ?""",
            (student_id, today),
        ).fetchone()
        if row is None:
            courses = self.study_courses(student["class_level"])
            lessons = [
                (course_id, lesson)
                for course_id, course in courses.items()
                for lesson in course.lessons
            ]
            if not lessons:
                raise ValueError("No curriculum lessons are available for this class.")
            index = (_local_now().date().toordinal()
                     + sum(ord(char) for char in student_id)) % len(lessons)
            course_id, lesson = lessons[index]
            task_key = ("read", "learn", "practice")[
                (_local_now().date().toordinal()
                 + student["class_level"]) % 3
            ]
            challenge_id = f"{today}:class-{student['class_level']}:{lesson.id}:{task_key}"
            with self._tx() as connection:
                connection.execute(
                    """INSERT OR IGNORE INTO daily_challenges
                       (student_id, challenge_date, challenge_id, class_level,
                        course_id, lesson_id, task_key)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (student_id, today, challenge_id, student["class_level"],
                     course_id, lesson.id, task_key),
                )
            row = self._conn.execute(
                """SELECT * FROM daily_challenges
                   WHERE student_id = ? AND challenge_date = ?""",
                (student_id, today),
            ).fetchone()
        course = self.study_courses(row["class_level"])[row["course_id"]]
        lesson = next(
            candidate for candidate in course.lessons
            if candidate.id == row["lesson_id"]
        )
        return {
            "challenge_id": row["challenge_id"],
            "date": row["challenge_date"],
            "class_level": row["class_level"],
            "course_id": row["course_id"],
            "lesson_id": row["lesson_id"],
            "task_key": row["task_key"],
            "chapter_title": lesson.chapter_hi if student["lang"] == "hi"
            else lesson.chapter_en,
            "objective": (lesson.hi if student["lang"] == "hi"
                          else lesson.en).focus,
            "completed": row["completed_at"] is not None,
        }

    def learning_journey(self, student_id: str, class_level: int,
                         language: str = "en") -> list[dict]:
        if language not in {"en", "hi"}:
            raise ValueError(f"Unsupported language: {language}")
        courses = self.study_courses(class_level)
        journey = []
        for course_id, course in courses.items():
            for lesson in course.lessons:
                quest = self.chapter_quest(
                    student_id, class_level, course_id, lesson.id, language
                )
                completed_tasks = sum(
                    task["completed"] for task in quest["tasks"]
                )
                progress = self._conn.execute(
                    """SELECT status FROM study_progress
                       WHERE student_id = ? AND class_level = ?
                         AND course_id = ? AND lesson_id = ?""",
                    (student_id, class_level, course_id, lesson.id),
                ).fetchone()
                if quest["completed"]:
                    state = "completed"
                elif completed_tasks or (progress and progress["status"] == "started"):
                    state = "current"
                else:
                    state = "upcoming"
                journey.append({
                    **quest,
                    "state": state,
                    "objective": (lesson.hi if language == "hi"
                                  else lesson.en).focus,
                })
        return journey

    def rewards_summary(self, student_id: str, limit: int = 20) -> dict:
        totals = self._conn.execute(
            """SELECT COALESCE(SUM(xp), 0) AS earned_xp,
                      COALESCE(SUM(coins), 0) AS earned_coins
               FROM reward_transactions WHERE student_id = ?""",
            (student_id,),
        ).fetchone()
        stars = self._conn.execute(
            """SELECT COUNT(*) FROM chapter_quest_tasks
               WHERE student_id = ? AND task_key = 'assessment'
                 AND completed_at IS NOT NULL""",
            (student_id,),
        ).fetchone()[0]
        transactions = self._conn.execute(
            """SELECT reward_type, xp, coins, details, created_at
               FROM reward_transactions WHERE student_id = ?
               ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (student_id, max(0, limit)),
        ).fetchall()
        concepts = [
            dict(row) for row in self._conn.execute(
                """SELECT concept_id, objective, status, updated_at
                   FROM concept_mastery WHERE student_id = ?
                   ORDER BY updated_at DESC LIMIT ?""",
                (student_id, max(0, limit)),
            )
        ]
        return {
            "stats": self.get_stats(student_id),
            "earned_xp": totals["earned_xp"],
            "earned_coins": totals["earned_coins"],
            "stars": stars,
            "transactions": [
                {
                    **dict(row),
                    "details": json.loads(row["details"] or "{}"),
                }
                for row in transactions
            ],
            "concepts_improved": concepts,
        }

    def record_attempt(self, student_id: str, experiment_id: str, skill_id: str, question_id: str,
                       correct: bool, hint_used: bool = False) -> dict:
        """Log one answered question and update BKT atomically. Returns the outcome."""
        params = SKILLS[skill_id].params
        p_before, attempts = self.get_mastery(student_id, skill_id)
        p_after = bkt.update(p_before, correct, params)
        now = _now()
        with self._tx() as c:
            c.execute("INSERT INTO events(id,student_id,experiment_id,skill_id,question_id,correct,hint_used,"
                      "p_before,p_after,ts) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (str(uuid.uuid4()), student_id, experiment_id, skill_id, question_id,
                       int(correct), int(hint_used), p_before, p_after, now))
            c.execute("INSERT INTO mastery(student_id,skill_id,p_known,attempts,updated_at,synced) "
                      "VALUES(?,?,?,?,?,0) ON CONFLICT(student_id,skill_id) DO UPDATE SET "
                      "p_known=excluded.p_known, attempts=excluded.attempts, "
                      "updated_at=excluded.updated_at, synced=0",
                      (student_id, skill_id, p_after, attempts + 1, now))
            self._insert_activity_event(
                c, student_id, "quiz_answered",
                activity_id=experiment_id,
                result="correct" if correct else "incorrect",
            )
        return {"p_before": p_before, "p_after": p_after, "attempts": attempts + 1,
                "action": bkt.next_action(p_after, attempts + 1)}

    # -------------------------------------------------------------- gamification
    def get_stats(self, student_id: str) -> dict:
        row = self._conn.execute("SELECT * FROM student_stats WHERE student_id=?", (student_id,)).fetchone()
        if not row:
            now = _now()
            with self._tx() as c:
                c.execute("INSERT INTO student_stats(student_id,xp,coins,streak,best_streak,badges,updated_at) "
                          "VALUES(?,0,0,0,0,'[]',?)", (student_id, now))
            return {"student_id": student_id, "xp": 0, "coins": 0, "streak": 0,
                    "best_streak": 0, "badges": [], "updated_at": now, "synced": 0}
        d = dict(row)
        try:
            d["badges"] = json.loads(d["badges"] or "[]")
        except ValueError:
            d["badges"] = []
        return d

    def apply_session_rewards(self, student_id: str, session) -> dict:
        """Fold a finished (or in-progress) quiz session into persistent XP/streak/badges."""
        stats = self.get_stats(student_id)
        last = session.history[-1] if session.history else None
        streak = last.streak if last else 0
        best = max(stats["best_streak"], session.best_streak, streak)
        badges = list(stats["badges"])
        earned = new_badges(badges, stats["xp"], session)
        badges.extend(earned)
        xp = stats["xp"] + (last.xp_gain if last else 0)
        coins = stats["coins"] + (last.coins_gain if last else 0)
        # persist running streak across questions in the same and later sessions
        now = _now()
        with self._tx() as c:
            c.execute("UPDATE student_stats SET xp=?, coins=?, streak=?, best_streak=?, badges=?, "
                      "updated_at=?, synced=0 WHERE student_id=?",
                      (xp, coins, streak, best, json.dumps(badges), now, student_id))
        out = self.get_stats(student_id)
        out["new_badges"] = earned
        return out

    # ----------------------------------------------------------------- sync
    def pending_counts(self) -> int:
        q = self._conn.execute
        return (q("SELECT COUNT(*) FROM events WHERE synced=0").fetchone()[0]
                + q("SELECT COUNT(*) FROM mastery WHERE synced=0").fetchone()[0]
                + q("SELECT COUNT(*) FROM students WHERE synced=0").fetchone()[0]
                + q("SELECT COUNT(*) FROM reward_transactions WHERE synced=0").fetchone()[0]
                + q("SELECT COUNT(*) FROM learning_activity_events WHERE synced=0").fetchone()[0])

    def unsynced_batch(self, limit: int = 500) -> dict:
        c = self._conn
        return {
            "students": [dict(r) for r in c.execute(
                "SELECT id,name,class_level,lang,created_at FROM students WHERE synced=0 LIMIT ?", (limit,))],
            "events": [dict(r) for r in c.execute(
                "SELECT id,student_id,experiment_id,skill_id,question_id,correct,hint_used,p_before,p_after,ts "
                "FROM events WHERE synced=0 ORDER BY ts LIMIT ?", (limit,))],
            "mastery": [dict(r) for r in c.execute(
                "SELECT student_id,skill_id,p_known,attempts,updated_at FROM mastery WHERE synced=0 LIMIT ?",
                (limit,))],
            "reward_transactions": [dict(r) for r in c.execute(
                """SELECT transaction_id, student_id, idempotency_key, reward_type,
                          xp, coins, details, created_at
                   FROM reward_transactions WHERE synced=0
                   ORDER BY created_at LIMIT ?""",
                (limit,))],
            "learning_activity_events": [dict(r) for r in c.execute(
                """SELECT id, student_id, activity_type, class_level, course_id,
                          lesson_id, chapter_id, concept_id, activity_id,
                          duration_seconds, result, occurred_at
                   FROM learning_activity_events WHERE synced = 0
                   ORDER BY occurred_at LIMIT ?""",
                (limit,))],
        }

    def mark_synced(self, batch: dict) -> None:
        with self._tx() as c:
            c.executemany("UPDATE students SET synced=1 WHERE id=?", [(s["id"],) for s in batch["students"]])
            c.executemany("UPDATE events SET synced=1 WHERE id=?", [(e["id"],) for e in batch["events"]])
            # Only mark mastery rows that have not changed since they were read.
            c.executemany("UPDATE mastery SET synced=1 WHERE student_id=? AND skill_id=? AND updated_at=?",
                          [(m["student_id"], m["skill_id"], m["updated_at"]) for m in batch["mastery"]])
            c.executemany(
                "UPDATE reward_transactions SET synced=1 WHERE transaction_id=?",
                [(reward["transaction_id"],)
                 for reward in batch.get("reward_transactions", [])],
            )
            c.executemany(
                "UPDATE learning_activity_events SET synced=1 WHERE id=?",
                [(event["id"],)
                 for event in batch.get("learning_activity_events", [])],
            )

    # -------------------------------------------------------------- teacher
    def class_summary(self) -> list[dict]:
        """Per-student average mastery and weakest skill, computed locally (no network)."""
        out = []
        for s in self.list_students():
            m = self.all_mastery(s["id"])
            attempted = {k: v for k, v in m.items() if v[1] > 0}
            avg = sum(p for p, _ in attempted.values()) / len(attempted) if attempted else None
            weakest = min(attempted, key=lambda k: attempted[k][0]) if attempted else None
            out.append({"id": s["id"], "name": s["name"], "class_level": s["class_level"],
                        "avg": avg, "weakest": weakest,
                        "attempts": sum(a for _, a in m.values())})
        return out
