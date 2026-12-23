import json

from bescientific.curriculum_validation import validate_curriculum
from bescientific.db import Database


def test_seeded_curriculum_passes_required_validation_with_edition_warnings():
    database = Database(":memory:")
    try:
        issues = validate_curriculum(database._conn)
        assert not [issue for issue in issues if issue.severity == "error"]
        assert any(issue.code == "unverified_edition_metadata" for issue in issues)
    finally:
        database.close()


def test_validator_reports_missing_data_and_broken_activity_payload():
    database = Database(":memory:")
    try:
        book = database._conn.execute(
            """SELECT book_id, content_version, official_book_reference
               FROM curriculum_books WHERE book_id = 'class-1-math'"""
        ).fetchone()
        chapter = database._conn.execute(
            """SELECT chapter_id, content_version FROM curriculum_chapters
               WHERE book_id = ? AND content_version = ?
               ORDER BY chapter_number LIMIT 1""",
            (book["book_id"], book["content_version"]),
        ).fetchone()
        activity = database._conn.execute(
            """SELECT activity_id, activity_data FROM curriculum_chapter_activities
               WHERE chapter_id = ? AND content_version = ?""",
            (chapter["chapter_id"], chapter["content_version"]),
        ).fetchone()
        database._conn.execute(
            """UPDATE curriculum_books SET expected_chapter_count = expected_chapter_count + 1,
                      official_book_reference = 'https://example.com/book'
               WHERE book_id = ? AND content_version = ?""",
            (book["book_id"], book["content_version"]),
        )
        database._conn.execute(
            """UPDATE curriculum_chapters SET learning_objectives = '{}'
               WHERE chapter_id = ? AND content_version = ?""",
            (chapter["chapter_id"], chapter["content_version"]),
        )
        database._conn.execute(
            """DELETE FROM curriculum_chapter_translations
               WHERE chapter_id = ? AND content_version = ? AND language = 'hi'""",
            (chapter["chapter_id"], chapter["content_version"]),
        )
        database._conn.execute(
            """UPDATE curriculum_chapter_activities SET activity_data = ?
               WHERE activity_id = ? AND content_version = ?""",
            (json.dumps([]), activity["activity_id"], chapter["content_version"]),
        )

        issues = validate_curriculum(database._conn)
        codes = {issue.code for issue in issues}
        assert "missing_chapters" in codes
        assert "invalid_book_reference" in codes
        assert "missing_learning_objectives" in codes
        assert "missing_translation" in codes
        assert "broken_activity_reference" in codes
    finally:
        database.close()


def test_validator_reports_orphan_activity_reference():
    database = Database(":memory:")
    try:
        activity = database._conn.execute(
            """SELECT activity_id, content_version
               FROM curriculum_chapter_activities LIMIT 1"""
        ).fetchone()
        database._conn.commit()
        database._conn.execute("PRAGMA foreign_keys = OFF")
        database._conn.execute(
            """UPDATE curriculum_chapter_activities SET chapter_id = ?
               WHERE activity_id = ? AND content_version = ?""",
            ("missing-chapter", activity["activity_id"], activity["content_version"]),
        )

        issues = validate_curriculum(database._conn)
        assert any(
            issue.code == "broken_activity_reference"
            and issue.entity_id == activity["activity_id"]
            for issue in issues
        )
    finally:
        database.close()
