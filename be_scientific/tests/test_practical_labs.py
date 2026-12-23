import pytest

from bescientific.db import Database
from bescientific.labs.practical import (
    PRACTICAL_LABS,
    CalculationRule,
    ClassificationRule,
    CountRule,
    MatchingRule,
    RequirementRule,
    SelectionRule,
    SequenceRule,
    Simulation,
    bind_lab,
    get_lab,
)


EXPECTED_LABS = {
    "math.counting",
    "math.add_subtract",
    "math.equal_groups",
    "math.multiplication",
    "math.division",
    "math.shapes",
    "math.measurement",
    "science.floating_sinking",
    "science.magnets",
    "science.plant_growth",
    "science.water_cycle",
    "science.light_shadows",
    "science.living_nonliving",
    "language.alphabet",
    "language.word_construction",
    "language.sentence_arrangement",
    "language.vocabulary_matching",
    "social.map_exploration",
    "social.directions",
    "social.community_helpers",
}


def _play_expected(simulation):
    rule = simulation.level.rule
    if isinstance(rule, (SelectionRule, CountRule)):
        for object_id in rule.expected_ids:
            simulation.tap(object_id)
    elif isinstance(rule, ClassificationRule):
        for object_id, category in rule.assignments:
            simulation.place(object_id, category)
    elif isinstance(rule, SequenceRule):
        for object_id in rule.expected_order:
            simulation.tap(object_id)
    elif isinstance(rule, CalculationRule):
        simulation.set_answer(rule.expected)
    elif isinstance(rule, RequirementRule):
        for object_id in rule.required_ids:
            simulation.tap(object_id)
    elif isinstance(rule, MatchingRule):
        for left_id, right_id in rule.pairs:
            simulation.match(left_id, right_id)
    else:
        raise AssertionError(f"Uncovered rule type: {type(rule).__name__}")
    return simulation.submit()


def test_catalog_contains_all_requested_modules_and_three_bilingual_levels():
    assert set(PRACTICAL_LABS) == EXPECTED_LABS
    for config in PRACTICAL_LABS.values():
        assert config.instructions_en and config.instructions_hi
        assert config.virtual_notice_en and config.virtual_notice_hi
        assert config.safety_en and config.safety_hi
        assert len(config.levels) == 3
        for level in config.levels:
            assert level.prompt_en and level.prompt_hi
            assert level.objective_en and level.objective_hi


@pytest.mark.parametrize("activity_id", sorted(EXPECTED_LABS))
@pytest.mark.parametrize("level_id", ("easy", "steady", "challenge"))
def test_each_lab_and_difficulty_runs_to_a_validated_result(activity_id, level_id):
    simulation = Simulation(get_lab(activity_id), level_id)
    result = _play_expected(simulation)

    assert result.completed
    assert result.correct is True
    assert simulation.state.attempts == 1
    assert simulation.state.feedback


def test_failed_choice_can_be_retried_and_reset():
    simulation = Simulation(get_lab("math.shapes"))
    simulation.tap("square")
    failed = simulation.submit()
    assert not failed.completed
    assert failed.correct is False

    simulation.reset()
    simulation.tap("circle")
    assert simulation.submit().completed
    simulation.reset()
    assert not simulation.state.selected_ids
    assert simulation.state.attempts == 0
    assert not simulation.state.completed


def test_hindi_feedback_is_selected_for_the_simulation_language():
    simulation = Simulation(get_lab("math.shapes"), language="hi")
    simulation.tap("circle")
    result = simulation.submit()
    assert result.completed
    assert "बहुत अच्छा" in result.feedback


def test_plant_model_shows_growth_as_virtual_care_controls_change():
    simulation = Simulation(get_lab("science.plant_growth"), "steady")
    assert "seed" in simulation.preview().lower()
    simulation.tap("water")
    assert "begins to grow" in simulation.preview().lower()
    simulation.tap("light")
    assert "young virtual plant" in simulation.preview().lower()
    assert simulation.submit().completed


def test_unknown_objects_and_invalid_actions_are_rejected():
    simulation = Simulation(get_lab("math.shapes"))
    with pytest.raises(ValueError, match="Unknown lab object"):
        simulation.tap("not-a-shape")
    with pytest.raises(ValueError, match="does not use a numeric"):
        simulation.set_answer(3)


def test_lab_can_be_bound_to_an_existing_chapter_concept():
    bound = bind_lab(
        get_lab("science.magnets"),
        "class-6-science-s01",
        "class-6-science-s01:concept:1",
    )
    assert bound.chapter_id == "class-6-science-s01"
    assert bound.concept_id == "class-6-science-s01:concept:1"
    with pytest.raises(ValueError, match="chapter and concept"):
        bind_lab(get_lab("science.magnets"), "", "concept-1")


def test_curriculum_link_and_progress_are_persistent_and_idempotent(tmp_path):
    database_path = tmp_path / "practical-labs.sqlite3"
    database = Database(database_path)
    student_id = database.create_student("Asha", 1)
    lesson = next(
        lesson for lesson in database.study_courses(1)["math"].lessons
        if lesson.id == "m03"
    )
    source = database.lesson_source(1, "math", lesson.id, "en")
    concept_id = f"{source.chapter_id}:concept:1"
    try:
        database.link_practical_lab(
            1, "math", lesson.id, concept_id, "math.counting"
        )
        database.link_practical_lab(
            1, "math", lesson.id, concept_id, "math.counting"
        )
        links = database.practical_labs_for_chapter(1, "math", lesson.id)
        assert [item["activity_id"] for item in links] == ["math.counting"]

        first = database.record_virtual_lab_progress(
            student_id, source.chapter_id, concept_id, "math.counting",
            "easy", False, False,
        )
        assert first["attempts"] == 1
        assert not first["completed"]
        second = database.record_virtual_lab_progress(
            student_id, source.chapter_id, concept_id, "math.counting",
            "steady", True, True,
        )
        assert second["attempts"] == 2
        assert second["completed"]
        assert second["completed_at"]
        later = database.record_virtual_lab_progress(
            student_id, source.chapter_id, concept_id, "math.counting",
            "easy", False, False,
        )
        assert later["attempts"] == 3
        assert later["completed"]
        assert later["best_level"] == "steady"
        with pytest.raises(ValueError, match="does not match"):
            database.link_practical_lab(
                1, "math", lesson.id, concept_id, "science.magnets"
            )
    finally:
        database.close()

    reopened = Database(database_path)
    try:
        persisted = reopened.virtual_lab_progress(
            student_id, source.chapter_id, concept_id, "math.counting"
        )
        assert persisted["attempts"] == 3
        assert persisted["completed"]
    finally:
        reopened.close()


def test_cannot_record_a_lab_not_linked_to_the_active_concept():
    database = Database(":memory:")
    student_id = database.create_student("Asha", 1)
    lesson = next(
        lesson for lesson in database.study_courses(1)["math"].lessons
        if lesson.id == "m03"
    )
    source = database.lesson_source(1, "math", lesson.id, "en")
    try:
        with pytest.raises(ValueError, match="not linked"):
            database.record_virtual_lab_progress(
                student_id, source.chapter_id,
                f"{source.chapter_id}:concept:1", "math.counting",
                "easy", True, True,
            )
    finally:
        database.close()
