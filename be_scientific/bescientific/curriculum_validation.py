"""Offline validation for the active, versioned curriculum catalog."""
from __future__ import annotations

import argparse
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class CurriculumIssue:
    code: str
    message: str
    entity_id: str
    severity: str = "error"

    def __str__(self) -> str:
        return f"{self.severity}: {self.code} [{self.entity_id}] {self.message}"


def _url_is_official_ncert_reference(value: str | None) -> bool:
    if not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname == "ncert.nic.in"


def validate_curriculum(connection: sqlite3.Connection) -> list[CurriculumIssue]:
    """Validate references and required bilingual content for active releases."""
    issues: list[CurriculumIssue] = []

    def add(code: str, message: str, entity_id: str,
            severity: str = "error") -> None:
        issues.append(CurriculumIssue(code, message, entity_id, severity))

    active_books = connection.execute(
        """SELECT b.* FROM curriculum_books b
           JOIN curriculum_classes cl
             ON cl.class_id = b.class_id
            AND cl.curriculum_version = b.content_version"""
    ).fetchall()
    active_chapters = connection.execute(
        """SELECT ch.*, b.class_id FROM curriculum_chapters ch
           JOIN curriculum_books b
             ON b.book_id = ch.book_id
            AND b.content_version = ch.content_version
           JOIN curriculum_classes cl
             ON cl.class_id = b.class_id
            AND cl.curriculum_version = ch.content_version"""
    ).fetchall()
    active_chapter_ids = {
        (row["chapter_id"], row["content_version"]) for row in active_chapters
    }

    duplicate_queries = (
        (
            "duplicate_book",
            """SELECT class_id || ':' || subject_id AS entity_id
               FROM curriculum_books
               GROUP BY class_id, subject_id, content_version
               HAVING COUNT(*) > 1""",
        ),
        (
            "duplicate_chapter",
            """SELECT book_id || ':' || chapter_number AS entity_id
               FROM curriculum_chapters
               GROUP BY book_id, content_version, chapter_number
               HAVING COUNT(*) > 1""",
        ),
        (
            "duplicate_section",
            """SELECT chapter_id || ':' || language || ':' || sequence_number
                      AS entity_id
               FROM curriculum_lesson_sections
               GROUP BY chapter_id, content_version, language, sequence_number
               HAVING COUNT(*) > 1""",
        ),
        (
            "duplicate_activity",
            """SELECT chapter_id || ':' || source_activity_id AS entity_id
               FROM curriculum_chapter_activities
               GROUP BY chapter_id, content_version, source_activity_id
               HAVING COUNT(*) > 1""",
        ),
    )
    for code, query in duplicate_queries:
        for row in connection.execute(query):
            add(code, "Duplicate curriculum records found.", row["entity_id"])

    for book in active_books:
        book_id = book["book_id"]
        if not _url_is_official_ncert_reference(
            book["official_book_reference"]
        ):
            add(
                "invalid_book_reference",
                "Book reference must link to the official NCERT domain.",
                book_id,
            )
        subject_languages = {
            row["language"] for row in connection.execute(
                """SELECT language FROM curriculum_subject_translations
                   WHERE subject_id = ? AND content_version = ?""",
                (book["subject_id"], book["content_version"]),
            )
        }
        for language in {"en", "hi"} - subject_languages:
            add(
                "missing_translation",
                f"Missing {language} subject name.",
                book["subject_id"],
            )
        rows = connection.execute(
            """SELECT language, book_title, official_book_reference
               FROM curriculum_book_translations
               WHERE book_id = ? AND content_version = ?""",
            (book_id, book["content_version"]),
        ).fetchall()
        book_translations = {row["language"]: row for row in rows}
        for language in ("en", "hi"):
            if language not in book_translations or not book_translations[language]["book_title"]:
                add("missing_translation", f"Missing {language} book title.", book_id)
            elif not _url_is_official_ncert_reference(
                book_translations[language]["official_book_reference"]
            ):
                add(
                    "invalid_book_reference",
                    f"{language} reference must link to the official NCERT domain.",
                    book_id,
                )
        if not book["edition"] or not book["academic_year"]:
            add(
                "unverified_edition_metadata",
                "Edition or academic year has not been verified against the current NCERT catalog.",
                book_id,
                "warning",
            )
        count = connection.execute(
            """SELECT COUNT(*) AS count FROM curriculum_chapters
               WHERE book_id = ? AND content_version = ?""",
            (book_id, book["content_version"]),
        ).fetchone()["count"]
        chapter_numbers = [
            row["chapter_number"] for row in connection.execute(
                """SELECT chapter_number FROM curriculum_chapters
                   WHERE book_id = ? AND content_version = ?
                   ORDER BY chapter_number""",
                (book_id, book["content_version"]),
            )
        ]
        if (count != book["expected_chapter_count"]
                or chapter_numbers != list(
                    range(1, book["expected_chapter_count"] + 1)
                )):
            add(
                "missing_chapters",
                f"Expected chapters numbered 1 through "
                f"{book['expected_chapter_count']}; found {chapter_numbers}.",
                book_id,
            )

    for chapter in active_chapters:
        chapter_id = chapter["chapter_id"]
        objectives_text = chapter["learning_objectives"]
        try:
            objectives = json.loads(objectives_text)
        except (TypeError, json.JSONDecodeError):
            objectives = None
        if not isinstance(objectives, dict) or any(
            not isinstance(objectives.get(language), list)
            or not any(isinstance(item, str) and item.strip()
                       for item in objectives[language])
            for language in ("en", "hi")
        ):
            add(
                "missing_learning_objectives",
                "Learning objectives must contain non-empty English and Hindi lists.",
                chapter_id,
            )
        translations = connection.execute(
            """SELECT language, chapter_title
               FROM curriculum_chapter_translations
               WHERE chapter_id = ? AND content_version = ?""",
            (chapter_id, chapter["content_version"]),
        ).fetchall()
        translated_languages = {
            row["language"] for row in translations if row["chapter_title"].strip()
        }
        for language in {"en", "hi"} - translated_languages:
            add(
                "missing_translation",
                f"Missing {language} chapter title.",
                chapter_id,
            )

        section_rows = connection.execute(
            """SELECT section_type, sequence_number, language, content
               FROM curriculum_lesson_sections
               WHERE chapter_id = ? AND content_version = ?""",
            (chapter_id, chapter["content_version"]),
        ).fetchall()
        section_languages: dict[tuple[str, int], set[str]] = {}
        for section in section_rows:
            key = (section["section_type"], section["sequence_number"])
            section_languages.setdefault(key, set()).add(section["language"])
            if not section["content"].strip():
                add("empty_section", "Lesson section content is empty.", chapter_id)
        for (section_type, sequence_number), languages in section_languages.items():
            if languages != {"en", "hi"}:
                add(
                    "missing_translation",
                    f"Section {section_type} #{sequence_number} is not bilingual.",
                    chapter_id,
                )
        if not section_languages:
            add("missing_translation", "Chapter has no translated lesson sections.",
                chapter_id)

    broken_book_refs = connection.execute(
        """SELECT ch.chapter_id FROM curriculum_chapters ch
           LEFT JOIN curriculum_books b
             ON b.book_id = ch.book_id
            AND b.content_version = ch.content_version
           WHERE b.book_id IS NULL"""
    ).fetchall()
    for row in broken_book_refs:
        add("invalid_book_reference", "Chapter points to a missing book.", row["chapter_id"])

    broken_section_refs = connection.execute(
        """SELECT s.section_id FROM curriculum_lesson_sections s
           LEFT JOIN curriculum_chapters ch
             ON ch.chapter_id = s.chapter_id
            AND ch.content_version = s.content_version
           WHERE ch.chapter_id IS NULL"""
    ).fetchall()
    for row in broken_section_refs:
        add("invalid_chapter_reference", "Section points to a missing chapter.",
            row["section_id"])

    broken_asset_refs = connection.execute(
        """SELECT a.asset_id FROM curriculum_chapter_assets a
           LEFT JOIN curriculum_chapters ch
             ON ch.chapter_id = a.chapter_id
            AND ch.content_version = a.content_version
           WHERE ch.chapter_id IS NULL"""
    ).fetchall()
    for row in broken_asset_refs:
        add("invalid_chapter_reference", "Asset points to a missing chapter.",
            row["asset_id"])

    broken_activity_refs = connection.execute(
        """SELECT a.activity_id, a.chapter_id, a.content_version,
                  a.source_activity_id, a.activity_data, ch.source_lesson_id
           FROM curriculum_chapter_activities a
           LEFT JOIN curriculum_chapters ch
             ON ch.chapter_id = a.chapter_id
            AND ch.content_version = a.content_version"""
    ).fetchall()
    for activity in broken_activity_refs:
        activity_id = activity["activity_id"]
        if activity["source_lesson_id"] is None:
            add("broken_activity_reference", "Activity points to a missing chapter.",
                activity_id)
        elif activity["source_activity_id"] != activity["source_lesson_id"]:
            add("broken_activity_reference",
                "Activity source does not match its chapter lesson.",
                activity_id)
        if (activity["chapter_id"], activity["content_version"]) not in active_chapter_ids:
            continue
        try:
            data = json.loads(activity["activity_data"])
            choices = data.get("choices")
            objects = data.get("objects")
            answer_index = data.get("answer_index")
            valid_choices = (
                isinstance(choices, list) and len(choices) >= 2
                and all(isinstance(choice, list) and len(choice) == 2
                        and all(isinstance(text, str) and text.strip()
                                for text in choice) for choice in choices)
            )
            valid_data = (
                isinstance(data.get("prompt_en"), str) and data["prompt_en"].strip()
                and isinstance(data.get("prompt_hi"), str) and data["prompt_hi"].strip()
                and valid_choices
                and isinstance(objects, list) and len(objects) == len(choices)
                and all(isinstance(item, str) and item for item in objects)
                and isinstance(answer_index, int) and not isinstance(answer_index, bool)
                and 0 <= answer_index < len(choices)
            )
        except (AttributeError, TypeError, json.JSONDecodeError):
            valid_data = False
        if not valid_data:
            add("broken_activity_reference",
                "Activity payload has invalid prompts, choices, objects, or answer index.",
                activity_id)

    return sorted(issues, key=lambda issue: (
        issue.severity != "error", issue.code, issue.entity_id
    ))


def validate_database(path: str | Path) -> list[CurriculumIssue]:
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    try:
        return validate_curriculum(connection)
    finally:
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    args = parser.parse_args(argv)
    issues = validate_database(args.database)
    for issue in issues:
        print(issue)
    errors = sum(issue.severity == "error" for issue in issues)
    warnings = len(issues) - errors
    print(f"Curriculum validation: {errors} error(s), {warnings} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
