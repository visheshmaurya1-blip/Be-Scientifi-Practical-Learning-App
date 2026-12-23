import pytest

from bescientific.db import Database
from bescientific.lesson_engine import (
    ACTIVITY_TEMPLATES,
    ACTIVITY_TYPES,
    LessonSection,
    StructuredLesson,
    build_lesson_experience,
    build_activity_config,
    extract_concepts,
    transform_lesson,
    validate_activity_config,
    validate_activity_response,
)
from bescientific.virtual_activities import VirtualActivity


@pytest.fixture
def structured_lesson():
    return StructuredLesson(
        chapter_id="class-1-math-m01",
        lesson_id="m01",
        title="Finding the Furry Cat!",
        language="en",
        learning_objectives=("Describe where an object is.",),
        sections=(
            LessonSection("introduction", "Introduction",
                          "Position and comparison", 1),
            LessonSection("concept_explanation", "Definition",
                          "Position describes where an object is.", 2),
            LessonSection("theory", "Theory",
                          "Use words such as above and below.", 3),
            LessonSection("real_life_example", "Real-life example",
                          "Find a toy under a chair.", 4),
            LessonSection("experiment", "Experiment",
                          "Place the toy beside, inside, and under a box.", 5),
            LessonSection("activity", "Activity",
                          "Place a toy beside the box.", 6),
            LessonSection("quiz", "Quick check",
                          "A ball is under a chair. Where is the ball?", 7),
            LessonSection("assessment", "Answer",
                          "Under the chair.", 8),
        ),
    )


def test_concept_extraction_uses_only_explicit_structured_sections(structured_lesson):
    concept = extract_concepts(structured_lesson)
    assert concept.main_concept == "Position and comparison"
    assert concept.sub_concepts == (
        "Position describes where an object is.",
        "Use words such as above and below.",
    )
    assert concept.definitions == ("Position describes where an object is.",)
    assert concept.real_world_examples == ("Find a toy under a chair.",)
    assert concept.learning_objectives == (
        "Describe where an object is.",
    )
    assert concept.possible_experiments == (
        "Place the toy beside, inside, and under a box.",
    )
    assert concept.practical_activities == ("Place a toy beside the box.",)
    assert concept.assessment_opportunities == (
        "A ball is under a chair. Where is the ball?",
    )


def test_transformation_reuses_source_text_without_making_up_examples(structured_lesson):
    transformation = transform_lesson(structured_lesson)
    assert transformation.simple_explanation == (
        "Position describes where an object is."
    )
    assert transformation.everyday_analogy == "Find a toy under a chair."
    assert transformation.step_by_step_demonstration == (
        "Place the toy beside, inside, and under a box."
    )
    assert transformation.interactive_activity == "Place a toy beside the box."
    assert transformation.knowledge_check == (
        "A ball is under a chair. Where is the ball?"
    )
    assert transformation.knowledge_answer == "Under the chair."

    sparse = StructuredLesson(
        chapter_id="class-1-science-s01",
        lesson_id="s01",
        title="Lesson",
        language="en",
        learning_objectives=(),
        sections=(),
    )
    empty_transform = transform_lesson(sparse)
    assert empty_transform.everyday_analogy == ""
    assert empty_transform.step_by_step_demonstration == ""
    assert empty_transform.knowledge_check == ""


def test_existing_virtual_lab_maps_to_valid_activity_configuration(structured_lesson):
    activity = VirtualActivity(
        "Move the toy under the chair.",
        "खिलौने को कुर्सी के नीचे रखें।",
        (("Under the chair", "कुर्सी के नीचे"),
         ("On the table", "मेज़ पर")),
        0,
    )
    experience = build_lesson_experience(
        structured_lesson, activity, ("toy_under", "toy_on")
    )
    config = experience.activity

    assert config.activity_id == "class-1-math-m01-activity"
    assert config.chapter_id == structured_lesson.chapter_id
    assert config.concept_id == experience.concept.concept_id
    assert config.activity_type == "drag_drop"
    assert config.objective == structured_lesson.learning_objectives[0]
    assert len(config.interactive_objects) == 2
    assert config.expected_outcome == "Under the chair"
    assert config.safety_instructions
    validate_activity_config(config)

    correct = validate_activity_response(config, ("toy_under",))
    wrong = validate_activity_response(config, ("toy_on",))
    assert correct.completed and correct.is_correct is True
    assert wrong.completed is False and wrong.is_correct is False
    assert "Correct" in correct.feedback
    assert "Not yet" in wrong.feedback


def test_missing_simulation_uses_observation_fallback(structured_lesson):
    config = build_activity_config(structured_lesson)
    assert config.activity_type == "observation"
    assert config.interactive_objects == ()
    assert config.validation_rules[0].rule_type == "acknowledge_observation"
    assert validate_activity_response(config).completed is False
    result = validate_activity_response(config, acknowledged=True)
    assert result.completed and result.is_correct is None
    assert result.expected_outcome == "There is no single correct observation."


def test_template_registry_supports_requested_activity_types():
    assert set(ACTIVITY_TEMPLATES) == set(ACTIVITY_TYPES)


def test_active_sqlite_lessons_transform_with_their_curated_virtual_activities():
    database = Database(":memory:")
    try:
        for class_level in range(1, 7):
            courses = database.study_courses(class_level)
            for course in courses.values():
                for lesson in course.lessons:
                    source = database.lesson_source(
                        class_level, course.id, lesson.id, "en"
                    )
                    activity, object_ids = database.virtual_activity(
                        class_level, course.id, lesson.id
                    )
                    experience = build_lesson_experience(
                        source, activity, object_ids
                    )
                    assert experience.activity.chapter_id == source.chapter_id
                    assert len(experience.activity.interactive_objects) == len(object_ids)
    finally:
        database.close()


def test_invalid_existing_activity_choices_are_rejected(structured_lesson):
    activity = VirtualActivity(
        "Choose an object.", "वस्तु चुनें।",
        (("Option", "विकल्प"),), 4,
    )
    with pytest.raises(ValueError, match="invalid choices"):
        build_activity_config(structured_lesson, existing_activity=activity,
                              object_ids=("option",))
