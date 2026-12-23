"""Pure calculations and deterministic recommendations for learner analytics."""
from __future__ import annotations

from collections import defaultdict


def _accuracy(correct: int, total: int) -> float | None:
    return round(correct * 100 / total, 1) if total else None


def build_student_analytics(snapshot: dict) -> dict:
    """Build a single student's report from a database-produced snapshot."""
    chapters = snapshot["chapters"]
    concepts = snapshot["concepts"]
    by_subject: dict[str, dict] = defaultdict(
        lambda: {"chapter_count": 0, "opened": 0, "completed": 0}
    )
    for chapter in chapters:
        progress = by_subject[chapter["course_id"]]
        progress["subject_id"] = chapter["course_id"]
        progress["subject_name"] = chapter["subject_name"]
        progress["chapter_count"] += 1
        progress["opened"] += int(chapter["status"] != "not_started")
        progress["completed"] += int(chapter["status"] == "completed")
    subjects = []
    for subject_id in sorted(by_subject):
        progress = by_subject[subject_id]
        progress["completion_percentage"] = (
            round(progress["completed"] * 100 / progress["chapter_count"], 1)
            if progress["chapter_count"] else 0.0
        )
        subjects.append(progress)

    learned = [
        item for item in concepts if item["status"] != "not_started"
    ]
    revision = [
        item for item in concepts
        if item["status"] in {"learning", "practiced", "understood"}
    ]
    strong = [item for item in concepts if item["status"] == "mastered"]
    quiz_total = snapshot["quiz_attempts"]
    quiz_correct = snapshot["quiz_correct"]
    assessment_total = snapshot["assessment_attempts"]
    assessment_correct = snapshot["assessment_correct"]
    knowledge_total = snapshot["knowledge_check_attempts"]
    knowledge_correct = snapshot["knowledge_check_correct"]
    goal = snapshot["daily_goal_minutes"]
    today_seconds = snapshot["today_time_seconds"]

    report = {
        "student_name": snapshot["student_name"],
        "language": snapshot["language"],
        "class_level": snapshot["class_level"],
        "chapters_opened": sum(
            chapter["status"] != "not_started" for chapter in chapters
        ),
        "chapters_completed": sum(
            chapter["status"] == "completed" for chapter in chapters
        ),
        "chapter_count": len(chapters),
        "concepts_learned": len(learned),
        "concepts_requiring_revision": revision,
        "strong_concepts": strong,
        "subject_progress": subjects,
        "chapter_progress": chapters,
        "practical_activities_attempted": snapshot["practical_attempts"],
        "practical_activities_completed": snapshot["practical_completions"],
        "quiz_accuracy": {
            "attempts": quiz_total,
            "correct": quiz_correct,
            "percentage": _accuracy(quiz_correct, quiz_total),
        },
        "assessment_performance": {
            "attempts": assessment_total,
            "correct": assessment_correct,
            "percentage": _accuracy(assessment_correct, assessment_total),
        },
        "knowledge_check_performance": {
            "attempts": knowledge_total,
            "correct": knowledge_correct,
            "percentage": _accuracy(knowledge_correct, knowledge_total),
        },
        "learning_streak": snapshot["learning_streak"],
        "time_spent_seconds": snapshot["time_spent_seconds"],
        "today_time_seconds": today_seconds,
        "daily_goal_minutes": goal,
        "daily_goal_percentage": min(
            100, round(today_seconds * 100 / (goal * 60))
        ) if goal else 0,
        "recent_activities": snapshot["recent_activities"],
        "weak_skills": snapshot["weak_skills"],
        "recommendations": [],
    }
    report["recommendations"] = recommend_learning(report)
    return report


def recommend_learning(report: dict) -> list[dict]:
    """Return small, evidence-based suggestions without generating curriculum facts."""
    language = report.get("language", "en")
    recommendations: list[dict] = []
    for concept in report["concepts_requiring_revision"][:3]:
        recommendations.append({
            "kind": "revision",
            "chapter_id": concept["chapter_id"],
            "concept_id": concept["concept_id"],
            "title": (
                f"Review: {concept['objective']}" if language == "en"
                else f"दोहराएँ: {concept['objective']}"
            ),
        })

    next_chapter = next(
        (chapter for chapter in report["chapter_progress"]
         if chapter["status"] != "completed"),
        None,
    )
    if next_chapter is not None:
        recommendations.append({
            "kind": "next_chapter",
            "chapter_id": next_chapter["chapter_id"],
            "course_id": next_chapter["course_id"],
            "lesson_id": next_chapter["lesson_id"],
            "title": (
                f"Next: {next_chapter['chapter_title']}" if language == "en"
                else f"अगला पाठ: {next_chapter['chapter_title']}"
            ),
        })

    accuracy = report["quiz_accuracy"]["percentage"]
    assessment = report["assessment_performance"]["percentage"]
    observed = [value for value in (accuracy, assessment) if value is not None]
    if observed and min(observed) < 60:
        recommendations.append({
            "kind": "easier_practice",
            "title": (
                "Try a guided practice activity." if language == "en"
                else "निर्देशित अभ्यास गतिविधि करें।"
            ),
        })
    elif observed and min(observed) >= 85:
        recommendations.append({
            "kind": "stretch",
            "title": (
                "Try a challenge-level activity." if language == "en"
                else "चुनौती स्तर की गतिविधि करें।"
            ),
        })
    elif report["practical_activities_attempted"] == 0:
        recommendations.append({
            "kind": "additional_practice",
            "title": (
                "Try a practical activity from a chapter you opened."
                if language == "en"
                else "खोले गए अध्याय की करके-देखें गतिविधि करें।"
            ),
        })

    for skill in report["weak_skills"][:2]:
        recommendations.append({
            "kind": "reinforcement",
            "skill_id": skill["skill_id"],
            "title": (
                f"Practise {skill['skill_name']} again."
                if language == "en"
                else f"{skill['skill_name']} का फिर अभ्यास करें।"
            ),
        })
    return recommendations
