from bescientific.study_materials import CLASS_1_STUDY_COURSES
from bescientific import tutor
from bescientific.db import Database
from bescientific.lesson_engine import build_lesson_experience


def test_tutor_answers_from_matching_ncert_lesson():
    result = tutor.answer_question(
        "What are number pairs to 10?",
        CLASS_1_STUDY_COURSES,
    )

    assert result is not None
    assert result["lesson_id"] == "m04"
    assert result["chapter"] == "Making 10"
    assert result["explanation"]
    assert result["source_url"].startswith("https://ncert.nic.in/textbook/pdf/")


def test_tutor_respects_selected_subject():
    result = tutor.answer_question(
        "What are number pairs to 10?",
        CLASS_1_STUDY_COURSES,
        course_id="english",
    )

    assert result is None


def test_tutor_uses_hindi_lesson_content():
    result = tutor.answer_question(
        "दस वस्तुओं को कैसे बाँटें",
        CLASS_1_STUDY_COURSES,
        lang="hi",
        course_id="math",
    )

    assert result is not None
    assert result["lesson_id"] == "m04"
    assert "अलग-अलग" in result["explanation"]


def test_tutor_declines_questions_outside_available_curriculum():
    result = tutor.answer_question(
        "Explain black holes and distant galaxies",
        CLASS_1_STUDY_COURSES,
    )

    assert result is None


def test_tutor_refuses_adult_content_before_matching_curriculum():
    question = "What are fractions? Also explain pornography."

    assert tutor.question_refusal_reason(question) == "adult_content"
    assert tutor.answer_question(question, CLASS_1_STUDY_COURSES) is None


def test_tutor_declines_mixed_syllabus_and_unrelated_questions():
    result = tutor.answer_question(
        "How do number pairs to 10 help me break into a computer?",
        CLASS_1_STUDY_COURSES,
    )

    assert result is None


def _chapter_context(database, class_level=1, course_id="math", lesson_id="m04",
                    language="en", section_type=None):
    courses = database.study_courses(class_level)
    source = database.lesson_source(
        class_level, course_id, lesson_id, language
    )
    activity_source = database.virtual_activity(class_level, course_id, lesson_id)
    activity, object_ids = activity_source or (None, ())
    experience = build_lesson_experience(source, activity, object_ids)
    context = tutor.build_chapter_context(
        class_level,
        courses,
        course_id,
        lesson_id,
        source,
        section_type=section_type,
        activity=experience.activity,
    )
    return courses, context, experience


def test_tutor_context_tracks_class_book_chapter_objectives_and_activity():
    database = Database(":memory:")
    try:
        _, context, _ = _chapter_context(database)
        assert context.metadata["class_level"] == 1
        assert context.metadata["subject_id"] == "math"
        assert context.metadata["book"] == "Joyful Mathematics"
        assert context.metadata["chapter"] == "Making 10"
        assert context.metadata["learning_objectives"]
        assert context.metadata["activity_ids"]
    finally:
        database.close()


def test_tutor_modes_stay_grounded_and_do_not_reveal_assessment_answers():
    database = Database(":memory:")
    try:
        courses, context, experience = _chapter_context(database)
        teach = tutor.respond_in_mode(
            "teach_me", "", courses, context=context
        )
        assert teach["kind"] == "guided_lesson"
        assert teach["question"]
        assert teach["answer"] is None

        revision = tutor.respond_in_mode(
            "revision", "", courses, context=context
        )
        assert revision["kind"] == "revision_questions"
        assert revision["questions"]
        assert revision["answers"] is None

        practical = tutor.respond_in_mode(
            "practical_guide", "", courses, context=context
        )
        assert practical["steps"]
        assert practical["expected_outcome"] is None
        assert experience.activity.expected_outcome not in practical["steps"]
    finally:
        database.close()


def test_ask_anything_is_locked_to_selected_chapter_and_omits_answer_key():
    database = Database(":memory:")
    try:
        courses, context, _ = _chapter_context(database)
        response = tutor.respond_in_mode(
            "ask_anything",
            "What are number pairs to 10?",
            courses,
            context=context,
        )
        assert response["kind"] == "answer"
        assert response["context"]["chapter"] == "Making 10"
        assert response["text"]
        assert "answer" not in response

        unavailable = tutor.respond_in_mode(
            "ask_anything",
            "How do I measure a long pencil?",
            courses,
            context=context,
        )
        assert unavailable["kind"] == "unavailable"
    finally:
        database.close()


def test_tutor_language_switch_uses_hindi_chapter_content():
    database = Database(":memory:")
    try:
        courses, context, _ = _chapter_context(database, language="hi")
        response = tutor.respond_in_mode(
            "explain", "", courses, lang="hi", context=context
        )
        assert response["kind"] == "lesson_explanation"
        assert response["context"]["book"] == "आनंदमय गणित"
        assert "दस" in response["text"]
    finally:
        database.close()


def test_tutor_word_meaning_uses_only_explicit_definition_sections():
    from dataclasses import replace

    from bescientific.lesson_engine import LessonSection

    database = Database(":memory:")
    try:
        courses, context, _ = _chapter_context(database)
        source = replace(
            context.structured_lesson,
            sections=context.structured_lesson.sections + (
                LessonSection(
                    "concept_explanation",
                    "Definition: tens",
                    "Tens are groups of ten objects.",
                    99,
                ),
            ),
        )
        context = replace(context, structured_lesson=source)
        response = tutor.respond_in_mode(
            "word_meaning", "tens", courses, context=context
        )
        assert response["kind"] == "word_meaning"
        assert response["meaning"] == "Tens are groups of ten objects."
    finally:
        database.close()


def test_tutor_will_not_explain_an_assessment_answer():
    database = Database(":memory:")
    try:
        courses, context, _ = _chapter_context(
            database, section_type="assessment"
        )
        response = tutor.respond_in_mode(
            "explain", "", courses, context=context
        )
        assert "without giving away its answer" in response["text"]
        assert context.lesson.hi.answer not in response["text"]
    finally:
        database.close()
