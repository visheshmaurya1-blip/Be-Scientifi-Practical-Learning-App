"""Deterministic, offline conversion of structured lessons into activities."""
from __future__ import annotations

from dataclasses import dataclass


ACTIVITY_TYPES = (
    "drag_drop",
    "object_sorting",
    "counting",
    "matching",
    "measurement",
    "virtual_experiment",
    "sequence_arrangement",
    "drawing_labeling",
    "simulation",
    "observation",
)


@dataclass(frozen=True)
class LessonSection:
    section_type: str
    title: str
    content: str
    sequence_number: int


@dataclass(frozen=True)
class StructuredLesson:
    chapter_id: str
    lesson_id: str
    title: str
    language: str
    learning_objectives: tuple[str, ...]
    sections: tuple[LessonSection, ...]
    difficulty_level: str | None = None


@dataclass(frozen=True)
class ExtractedConcept:
    concept_id: str
    main_concept: str
    sub_concepts: tuple[str, ...]
    definitions: tuple[str, ...]
    real_world_examples: tuple[str, ...]
    learning_objectives: tuple[str, ...]
    possible_experiments: tuple[str, ...]
    practical_activities: tuple[str, ...]
    assessment_opportunities: tuple[str, ...]


@dataclass(frozen=True)
class LessonTransformation:
    simple_explanation: str
    everyday_analogy: str
    step_by_step_demonstration: str
    interactive_activity: str
    knowledge_check: str
    knowledge_answer: str


@dataclass(frozen=True)
class InteractiveObject:
    object_id: str
    label_en: str
    label_hi: str
    visual_id: str


@dataclass(frozen=True)
class ActivityTemplate:
    activity_type: str
    title_en: str
    title_hi: str
    materials_en: tuple[str, ...]
    materials_hi: tuple[str, ...]
    safety_en: str
    safety_hi: str


@dataclass(frozen=True)
class ActivityRule:
    rule_type: str
    expected_object_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ActivityFeedback:
    correct_en: str
    correct_hi: str
    retry_en: str
    retry_hi: str
    observed_en: str
    observed_hi: str


@dataclass(frozen=True)
class ActivityConfig:
    activity_id: str
    chapter_id: str
    concept_id: str
    activity_type: str
    objective: str
    instructions: str
    materials: tuple[str, ...]
    interactive_objects: tuple[InteractiveObject, ...]
    expected_outcome: str
    validation_rules: tuple[ActivityRule, ...]
    feedback: ActivityFeedback
    difficulty_level: str
    safety_instructions: str
    language: str


@dataclass(frozen=True)
class ActivityResult:
    completed: bool
    is_correct: bool | None
    feedback: str
    expected_outcome: str


@dataclass(frozen=True)
class LessonExperience:
    lesson_title: str
    language: str
    concept: ExtractedConcept
    transformation: LessonTransformation
    activity: ActivityConfig
    prediction_prompt: str
    result_explanation: str


ACTIVITY_TEMPLATES = {
    "drag_drop": ActivityTemplate(
        "drag_drop", "Move the object", "वस्तु को रखें",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "This activity uses on-screen objects only.",
        "इस गतिविधि में केवल स्क्रीन पर दी गई वस्तुओं का उपयोग होता है।",
    ),
    "object_sorting": ActivityTemplate(
        "object_sorting", "Sort the objects", "वस्तुओं को छाँटें",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "Use only the objects shown on screen.",
        "केवल स्क्रीन पर दिखाई गई वस्तुओं का उपयोग करें।",
    ),
    "counting": ActivityTemplate(
        "counting", "Count the objects", "वस्तुओं को गिनें",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "Use only the objects shown on screen.",
        "केवल स्क्रीन पर दिखाई गई वस्तुओं का उपयोग करें।",
    ),
    "matching": ActivityTemplate(
        "matching", "Match the pair", "जोड़ी मिलाएँ",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "Use only the objects shown on screen.",
        "केवल स्क्रीन पर दिखाई गई वस्तुओं का उपयोग करें।",
    ),
    "measurement": ActivityTemplate(
        "measurement", "Compare or measure", "तुलना या माप करें",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "This activity uses on-screen objects only.",
        "इस गतिविधि में केवल स्क्रीन पर दी गई वस्तुओं का उपयोग होता है।",
    ),
    "virtual_experiment": ActivityTemplate(
        "virtual_experiment", "Try the virtual experiment", "आभासी प्रयोग करें",
        ("On-screen experiment objects",), ("स्क्रीन पर प्रयोग की वस्तुएँ",),
        "This experiment uses on-screen objects only.",
        "इस प्रयोग में केवल स्क्रीन पर दी गई वस्तुओं का उपयोग होता है।",
    ),
    "sequence_arrangement": ActivityTemplate(
        "sequence_arrangement", "Arrange the sequence", "क्रम व्यवस्थित करें",
        ("On-screen objects",), ("स्क्रीन पर दी गई वस्तुएँ",),
        "Use only the objects shown on screen.",
        "केवल स्क्रीन पर दिखाई गई वस्तुओं का उपयोग करें।",
    ),
    "drawing_labeling": ActivityTemplate(
        "drawing_labeling", "Draw and label", "चित्र बनाएँ और नाम लिखें",
        ("Paper and pencil, with adult guidance when needed",),
        ("कागज़ और पेंसिल; आवश्यकता पर वयस्क की सहायता लें",),
        "Use drawing tools safely and ask an adult for help if needed.",
        "चित्र बनाने की वस्तुओं का सुरक्षित उपयोग करें और ज़रूरत पर वयस्क से मदद लें।",
    ),
    "simulation": ActivityTemplate(
        "simulation", "Run the simulation", "सिमुलेशन चलाएँ",
        ("On-screen simulation objects",), ("स्क्रीन पर सिमुलेशन की वस्तुएँ",),
        "This activity uses on-screen objects only.",
        "इस गतिविधि में केवल स्क्रीन पर दी गई वस्तुओं का उपयोग होता है।",
    ),
    "observation": ActivityTemplate(
        "observation", "Observe and discuss", "ध्यान से देखें और चर्चा करें",
        ("No special materials",), ("किसी विशेष सामग्री की आवश्यकता नहीं",),
        "Choose a safe example and ask an adult before handling unfamiliar objects.",
        "सुरक्षित उदाहरण चुनें और अनजान वस्तुओं को छूने से पहले वयस्क से पूछें।",
    ),
}


_LANGUAGES = {"en", "hi"}
_DEFINITION_TITLES = {"definition", "परिभाषा"}
_ANSWER_TITLES = {"answer", "उत्तर"}
_ACTIVITY_FEEDBACK = ActivityFeedback(
    "Correct! Compare your choice with the expected outcome.",
    "सही! अपने चुनाव की अपेक्षित परिणाम से तुलना करें।",
    "Not yet. Review the instructions and try again.",
    "अभी नहीं। निर्देश फिर पढ़ें और दोबारा प्रयास करें।",
    "Thank you for completing the observation.",
    "अवलोकन पूरा करने के लिए धन्यवाद।",
)


def _section_text(lesson: StructuredLesson, *section_types: str) -> tuple[str, ...]:
    return tuple(
        section.content.strip()
        for section in lesson.sections
        if section.section_type in section_types and section.content.strip()
    )


def extract_concepts(lesson: StructuredLesson) -> ExtractedConcept:
    """Extract only facts explicitly present in the structured lesson."""
    if lesson.language not in _LANGUAGES:
        raise ValueError(f"Unsupported lesson language: {lesson.language}")
    introductions = _section_text(lesson, "introduction")
    explanations = _section_text(lesson, "concept_explanation", "theory")
    main_concept = (introductions or explanations or (lesson.title,))[0]
    definitions = tuple(
        section.content.strip()
        for section in lesson.sections
        if any(section.title.strip().casefold().startswith(title)
               for title in _DEFINITION_TITLES)
        and section.content.strip()
    )
    assessments = tuple(
        section.content.strip()
        for section in lesson.sections
        if section.section_type in {"quiz", "revision"}
        or (
            section.section_type == "assessment"
            and section.title.strip().casefold() not in _ANSWER_TITLES
        )
        if section.content.strip()
    )
    return ExtractedConcept(
        concept_id=f"{lesson.chapter_id}:concept:1",
        main_concept=main_concept,
        sub_concepts=explanations,
        definitions=definitions,
        real_world_examples=_section_text(lesson, "real_life_example"),
        learning_objectives=lesson.learning_objectives,
        possible_experiments=_section_text(lesson, "experiment"),
        practical_activities=_section_text(lesson, "activity"),
        assessment_opportunities=assessments,
    )


def transform_lesson(lesson: StructuredLesson,
                     concept: ExtractedConcept | None = None) -> LessonTransformation:
    """Assemble a child-ready flow from source text without generating facts."""
    concept = concept or extract_concepts(lesson)
    explanation = concept.sub_concepts or (concept.main_concept,)
    demonstration = concept.possible_experiments or concept.practical_activities
    assessment = concept.assessment_opportunities
    return LessonTransformation(
        simple_explanation=explanation[0] if explanation else "",
        everyday_analogy=(
            concept.real_world_examples[0] if concept.real_world_examples else ""
        ),
        step_by_step_demonstration=demonstration[0] if demonstration else "",
        interactive_activity=(
            concept.practical_activities[0]
            if concept.practical_activities else ""
        ),
        knowledge_check=assessment[0] if assessment else "",
        knowledge_answer=(
            _section_text(lesson, "assessment")[0]
            if _section_text(lesson, "assessment") else ""
        ),
    )


def _classify_activity(instructions: str, has_experiment: bool) -> str:
    text = instructions.casefold()

    def contains(*tokens: str) -> bool:
        return any(token in text for token in tokens)

    if contains("measure", "longer", "shorter", "length", "centimet", "माप", "लंबा", "सेमी"):
        return "measurement"
    if contains("count", "how many", "altogether", "गिन", "कितने"):
        return "counting"
    if contains("sort", "classify", "छाँट", "वर्गीक"):
        return "object_sorting"
    if contains("match", "pair", "मिलाएँ", "जोड़ी"):
        return "matching"
    if contains("sequence", "pattern", "first to last", "arrange", "क्रम", "पहले"):
        return "sequence_arrangement"
    if contains("draw", "label", "चित्र बनाएँ", "नाम लिखें"):
        return "drawing_labeling"
    if contains("move", "place", "position", "under", "inside", "ऊपर", "नीचे", "अंदर", "रखें"):
        return "drag_drop"
    if contains("simulation", "simulate", "सिमुलेशन"):
        return "simulation"
    if has_experiment or contains("experiment", "प्रयोग"):
        return "virtual_experiment"
    if contains("observe", "look at", "watch", "देखें", "अवलोकन"):
        return "observation"
    return "observation"


def _difficulty(lesson: StructuredLesson) -> str:
    if lesson.difficulty_level:
        return lesson.difficulty_level
    number = lesson.chapter_id.split("-", 2)[1] if lesson.chapter_id.startswith("class-") else ""
    try:
        class_level = int(number)
    except ValueError:
        return "developing"
    if class_level <= 2:
        return "beginner"
    if class_level <= 4:
        return "intermediate"
    return "stretch"


def build_activity_config(
    lesson: StructuredLesson,
    concept: ExtractedConcept | None = None,
    existing_activity=None,
    object_ids: tuple[str, ...] = (),
) -> ActivityConfig:
    """Map a lesson to a curated activity template or a safe observation fallback."""
    concept = concept or extract_concepts(lesson)
    if lesson.language not in _LANGUAGES:
        raise ValueError(f"Unsupported lesson language: {lesson.language}")
    if not lesson.chapter_id:
        raise ValueError("An activity requires a chapter ID.")

    english = lesson.language == "en"
    template = ACTIVITY_TEMPLATES["observation"]
    objects: tuple[InteractiveObject, ...] = ()
    rules: tuple[ActivityRule, ...] = ()
    expected_outcome = (
        "There is no single correct observation."
        if english else "अवलोकन का कोई एक सही उत्तर नहीं है।"
    )
    if existing_activity is not None:
        if len(object_ids) != len(existing_activity.choices):
            raise ValueError("Activity object IDs must match its choice count.")
        prompt = (
            existing_activity.prompt_en if english
            else existing_activity.prompt_hi
        )
        choices = existing_activity.choices
        answer_index = existing_activity.answer_index
        if (not choices
                or not isinstance(answer_index, int)
                or isinstance(answer_index, bool)
                or not 0 <= answer_index < len(choices)
                or any(not isinstance(choice, (tuple, list)) or len(choice) != 2
                       or any(not isinstance(label, str) or not label.strip()
                              for label in choice) for choice in choices)):
            raise ValueError("Existing virtual activity has invalid choices.")
        if (len(object_ids) != len(choices)
                or any(not isinstance(object_id, str) or not object_id
                       for object_id in object_ids)
                or len(set(object_ids)) != len(object_ids)):
            raise ValueError("Activity object IDs must be unique and match its choices.")
        template_type = _classify_activity(
            prompt, bool(concept.possible_experiments)
        )
        template = ACTIVITY_TEMPLATES[template_type]
        objects = tuple(
            InteractiveObject(
                object_id=object_ids[index],
                label_en=choice[0],
                label_hi=choice[1],
                visual_id=object_ids[index],
            )
            for index, choice in enumerate(choices)
        )
        expected = choices[answer_index]
        expected_outcome = expected[0] if english else expected[1]
        rules = (ActivityRule(
            "select_expected_object",
            (object_ids[answer_index],),
        ),)
        instructions = prompt
        activity_id = f"{lesson.chapter_id}-activity"
    else:
        sections = _section_text(lesson, "activity", "real_life_example")
        instructions = (
            sections[0] if sections else
            ("Discuss the lesson with a teacher or classmate."
             if english else "शिक्षक या सहपाठी के साथ पाठ पर चर्चा करें।")
        )
        template = ACTIVITY_TEMPLATES["observation"]
        rules = (ActivityRule("acknowledge_observation"),)
        activity_id = f"{lesson.chapter_id}-observation"

    materials = template.materials_en if english else template.materials_hi
    safety = template.safety_en if english else template.safety_hi
    objective = (
        lesson.learning_objectives[0]
        if lesson.learning_objectives else concept.main_concept
    )
    config = ActivityConfig(
        activity_id=activity_id,
        chapter_id=lesson.chapter_id,
        concept_id=concept.concept_id,
        activity_type=template.activity_type,
        objective=objective,
        instructions=instructions,
        materials=materials,
        interactive_objects=objects,
        expected_outcome=expected_outcome,
        validation_rules=rules,
        feedback=_ACTIVITY_FEEDBACK,
        difficulty_level=_difficulty(lesson),
        safety_instructions=safety,
        language=lesson.language,
    )
    validate_activity_config(config)
    return config


def validate_activity_config(config: ActivityConfig) -> None:
    if config.activity_type not in ACTIVITY_TEMPLATES:
        raise ValueError(f"Unsupported activity type: {config.activity_type}")
    required = (
        config.activity_id, config.chapter_id, config.concept_id, config.objective,
        config.instructions, config.expected_outcome, config.difficulty_level,
        config.safety_instructions,
    )
    if any(not value.strip() for value in required):
        raise ValueError("Activity configuration is missing a required field.")
    if config.language not in _LANGUAGES:
        raise ValueError(f"Unsupported activity language: {config.language}")
    if len(config.validation_rules) != 1:
        raise ValueError("Each activity must have exactly one validation rule.")
    if any(not value.strip() for value in (
        config.feedback.correct_en, config.feedback.correct_hi,
        config.feedback.retry_en, config.feedback.retry_hi,
        config.feedback.observed_en, config.feedback.observed_hi,
    )):
        raise ValueError("Activity feedback must be provided in English and Hindi.")
    object_ids = [item.object_id for item in config.interactive_objects]
    if len(object_ids) != len(set(object_ids)):
        raise ValueError("Activity object IDs must be unique.")
    for rule in config.validation_rules:
        if rule.rule_type == "select_expected_object":
            if not rule.expected_object_ids or not set(rule.expected_object_ids) <= set(object_ids):
                raise ValueError("Selection rules must reference configured objects.")
        elif rule.rule_type == "acknowledge_observation":
            if config.activity_type != "observation" or object_ids:
                raise ValueError("Observation fallback must not require simulation objects.")
        else:
            raise ValueError(f"Unsupported activity validation rule: {rule.rule_type}")


def validate_activity_response(
    config: ActivityConfig,
    selected_object_ids: tuple[str, ...] = (),
    acknowledged: bool = False,
) -> ActivityResult:
    validate_activity_config(config)
    configured_ids = {item.object_id for item in config.interactive_objects}
    if any(object_id not in configured_ids for object_id in selected_object_ids):
        raise ValueError("Activity response references an unknown object.")
    for rule in config.validation_rules:
        if rule.rule_type == "select_expected_object":
            if len(selected_object_ids) != 1:
                return ActivityResult(
                    False, None,
                    ("Choose one object before continuing."
                     if config.language == "en" else "आगे बढ़ने से पहले एक वस्तु चुनें।"),
                    config.expected_outcome,
                )
            is_correct = selected_object_ids[0] in rule.expected_object_ids
            feedback = (
                config.feedback.correct_en if is_correct and config.language == "en"
                else config.feedback.correct_hi if is_correct
                else config.feedback.retry_en if config.language == "en"
                else config.feedback.retry_hi
            )
            return ActivityResult(
                is_correct, is_correct, feedback, config.expected_outcome
            )
        if rule.rule_type == "acknowledge_observation":
            if not acknowledged:
                return ActivityResult(
                    False, None,
                    ("Complete the observation before continuing."
                     if config.language == "en"
                     else "आगे बढ़ने से पहले अवलोकन पूरा करें।"),
                    config.expected_outcome,
                )
            return ActivityResult(
                True, None,
                (config.feedback.observed_en if config.language == "en"
                 else config.feedback.observed_hi),
                config.expected_outcome,
            )
    raise ValueError("Activity configuration has no validation rules.")


def build_lesson_experience(
    lesson: StructuredLesson,
    existing_activity=None,
    object_ids: tuple[str, ...] = (),
) -> LessonExperience:
    concept = extract_concepts(lesson)
    transformation = transform_lesson(lesson, concept)
    activity = build_activity_config(
        lesson, concept, existing_activity, object_ids
    )
    english = lesson.language == "en"
    prediction = (
        "What do you think will happen when you try this activity?"
        if english else "इस गतिविधि को करते समय आपके विचार से क्या होगा?"
    )
    return LessonExperience(
        lesson_title=lesson.title,
        language=lesson.language,
        concept=concept,
        transformation=transformation,
        activity=activity,
        prediction_prompt=prediction,
        result_explanation=activity.expected_outcome,
    )
