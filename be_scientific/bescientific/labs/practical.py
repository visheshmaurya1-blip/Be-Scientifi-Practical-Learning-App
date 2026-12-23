"""Offline, data-driven virtual practicals with UI-independent simulation state."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias


@dataclass(frozen=True)
class LabObject:
    object_id: str
    label_en: str
    label_hi: str
    visual_id: str
    value: int | None = None


@dataclass(frozen=True)
class SelectionRule:
    expected_ids: tuple[str, ...]
    multiple: bool = False


@dataclass(frozen=True)
class CountRule:
    expected_ids: tuple[str, ...]


@dataclass(frozen=True)
class ClassificationRule:
    categories: tuple[str, ...]
    assignments: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SequenceRule:
    expected_order: tuple[str, ...]


@dataclass(frozen=True)
class CalculationRule:
    operands: tuple[int, ...]
    operator: str
    expected: int


@dataclass(frozen=True)
class RequirementRule:
    required_ids: tuple[str, ...]
    preview_stages: tuple[tuple[int, str, str], ...] = ()


@dataclass(frozen=True)
class MatchingRule:
    pairs: tuple[tuple[str, str], ...]


LabRule: TypeAlias = (
    SelectionRule | CountRule | ClassificationRule | SequenceRule
    | CalculationRule | RequirementRule | MatchingRule
)


@dataclass(frozen=True)
class LabLevel:
    level_id: str
    difficulty: str
    prompt_en: str
    prompt_hi: str
    objective_en: str
    objective_hi: str
    rule: LabRule


@dataclass(frozen=True)
class LabConfig:
    activity_id: str
    subject: str
    title_en: str
    title_hi: str
    instructions_en: str
    instructions_hi: str
    objects: tuple[LabObject, ...]
    levels: tuple[LabLevel, ...]
    safety_en: str
    safety_hi: str
    virtual_notice_en: str
    virtual_notice_hi: str
    correct_en: str
    correct_hi: str
    retry_en: str
    retry_hi: str
    chapter_id: str | None = None
    concept_id: str | None = None


@dataclass(frozen=True)
class LabResult:
    completed: bool
    correct: bool | None
    feedback: str
    expected_outcome: str = ""


@dataclass
class SimulationState:
    selected_ids: list[str] = field(default_factory=list)
    placements: dict[str, str] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    matches: dict[str, str] = field(default_factory=dict)
    first_match_id: str | None = None
    answer: int | None = None
    attempts: int = 0
    completed: bool = False
    feedback: str = ""


def _o(object_id: str, en: str, hi: str, visual: str | None = None,
       value: int | None = None) -> LabObject:
    return LabObject(object_id, en, hi, visual or object_id, value)


def _level(level_id: str, difficulty: str, prompt_en: str, prompt_hi: str,
           objective_en: str, objective_hi: str, rule: LabRule) -> LabLevel:
    return LabLevel(
        level_id, difficulty, prompt_en, prompt_hi,
        objective_en, objective_hi, rule,
    )


def _lab(activity_id: str, subject: str, title_en: str, title_hi: str,
         instructions_en: str, instructions_hi: str,
         objects: tuple[LabObject, ...], levels: tuple[LabLevel, ...],
         safety_en: str = "Use only the on-screen objects. This is not a physical experiment.",
         safety_hi: str = "केवल स्क्रीन की वस्तुएँ उपयोग करें। यह वास्तविक प्रयोग नहीं है।"
         ) -> LabConfig:
    return LabConfig(
        activity_id, subject, title_en, title_hi,
        instructions_en, instructions_hi, objects, levels,
        safety_en, safety_hi,
        "Virtual simulation only — no real materials are used.",
        "केवल आभासी सिमुलेशन — इसमें असली सामग्री का उपयोग नहीं होता।",
        "Great thinking! Your result matches the learning goal.",
        "बहुत अच्छा! आपका परिणाम सीखने के उद्देश्य से मेल खाता है।",
        "Not quite. Look at the objects and try again.",
        "अभी सही नहीं। वस्तुओं को देखकर फिर कोशिश करें।",
    )


_count_objects = tuple(
    _o(f"counter_{i}", f"Counter {i}", f"गोटी {i}", "groups_8")
    for i in range(1, 10)
)
_math_answers = tuple(
    _o(f"answer_{i}", str(i), str(i), f"placevalue_{i}", i)
    for i in range(0, 25)
)


PRACTICAL_LABS: dict[str, LabConfig] = {
    "math.counting": _lab(
        "math.counting", "mathematics", "Count the counters", "गोटियाँ गिनें",
        "Tap each counter once, then check your count.",
        "हर गोटी को एक बार छुएँ, फिर अपनी गिनती जाँचें।",
        _count_objects,
        tuple(_level(
            name, difficulty, f"Count and select {count} counters.",
            f"गिनकर {count} गोटियाँ चुनें।",
            "Count a set of objects accurately.",
            "वस्तुओं के समूह को सही गिनें।",
            CountRule(tuple(f"counter_{i}" for i in range(1, count + 1))),
        ) for name, difficulty, count in (
            ("easy", "beginner", 3), ("steady", "intermediate", 5),
            ("challenge", "stretch", 8),
        )),
    ),
    "math.add_subtract": _lab(
        "math.add_subtract", "mathematics", "Add and take away", "जोड़ें और घटाएँ",
        "Choose the number that completes the sum or difference.",
        "जोड़ या घटाव पूरा करने वाली संख्या चुनें।",
        _math_answers,
        (
            _level("easy", "beginner", "2 + 3 = ?", "2 + 3 = ?",
                   "Find a total by joining groups.", "समूह जोड़कर कुल संख्या जानें।",
                   CalculationRule((2, 3), "+", 5)),
            _level("steady", "intermediate", "9 - 4 = ?", "9 - 4 = ?",
                   "Find how many remain after taking away.", "कुछ हटाने के बाद बची संख्या जानें।",
                   CalculationRule((9, 4), "-", 5)),
            _level("challenge", "stretch", "12 + 7 - 5 = ?", "12 + 7 - 5 = ?",
                   "Solve a two-step number story.", "दो चरणों वाली संख्या पहेली हल करें।",
                   CalculationRule((12, 7, 5), "+-", 14)),
        ),
    ),
    "math.equal_groups": _lab(
        "math.equal_groups", "mathematics", "Make equal groups", "बराबर समूह बनाएँ",
        "Work out how many objects are in all the equal groups.",
        "बराबर समूहों में कुल वस्तुएँ गिनें।",
        _math_answers,
        tuple(_level(
            name, difficulty, prompt, prompt,
            "Represent equal groups with a total.", "बराबर समूहों को कुल संख्या से दिखाएँ।",
            CalculationRule(values, "groups", expected),
        ) for name, difficulty, prompt, values, expected in (
            ("easy", "beginner", "2 groups of 2 = ?", (2, 2), 4),
            ("steady", "intermediate", "3 groups of 3 = ?", (3, 3), 9),
            ("challenge", "stretch", "4 groups of 4 = ?", (4, 4), 16),
        )),
    ),
    "math.multiplication": _lab(
        "math.multiplication", "mathematics", "Build a multiplication story",
        "गुणा की कहानी बनाएँ",
        "Choose the product shown by the equal groups.",
        "बराबर समूहों से बनने वाला गुणनफल चुनें।",
        _math_answers,
        tuple(_level(
            name, difficulty, prompt, prompt,
            "Connect equal groups with multiplication.", "बराबर समूहों को गुणा से जोड़ें।",
            CalculationRule((a, b), "×", a * b),
        ) for name, difficulty, prompt, a, b in (
            ("easy", "beginner", "2 × 3 = ?", 2, 3),
            ("steady", "intermediate", "4 × 5 = ?", 4, 5),
            ("challenge", "stretch", "6 × 4 = ?", 6, 4),
        )),
    ),
    "math.division": _lab(
        "math.division", "mathematics", "Share equally", "बराबर बाँटें",
        "Share the objects equally. Choose how many each group gets.",
        "वस्तुओं को बराबर बाँटें। हर समूह में कितनी आएँगी, चुनें।",
        _math_answers,
        tuple(_level(
            name, difficulty, prompt, prompt,
            "Share a total equally between groups.", "कुल वस्तुओं को समूहों में बराबर बाँटें।",
            CalculationRule((total, groups), "÷", total // groups),
        ) for name, difficulty, prompt, total, groups in (
            ("easy", "beginner", "Share 6 between 2 groups.", 6, 2),
            ("steady", "intermediate", "Share 12 between 3 groups.", 12, 3),
            ("challenge", "stretch", "Share 20 between 4 groups.", 20, 4),
        )),
    ),
    "math.shapes": _lab(
        "math.shapes", "mathematics", "Find the shape", "आकार पहचानें",
        "Look at the shape clues and tap the matching shape.",
        "आकार के संकेत पढ़ें और सही आकार छुएँ।",
        (_o("circle", "Circle", "वृत्त", "shape_circle"),
         _o("triangle", "Triangle", "त्रिभुज", "shape_triangle"),
         _o("square", "Square", "वर्ग", "shape_square"),
         _o("rectangle", "Rectangle", "आयत", "shape_rectangle")),
        tuple(_level(
            name, difficulty, prompt, hi, objective, objective_hi,
            SelectionRule((answer,)),
        ) for name, difficulty, prompt, hi, answer, objective, objective_hi in (
            ("easy", "beginner", "Which shape is round?", "कौन-सा आकार गोल है?",
             "circle", "Recognize a circle.", "वृत्त पहचानें।"),
            ("steady", "intermediate", "Which shape has 3 sides?", "किस आकार की 3 भुजाएँ हैं?",
             "triangle", "Connect a shape with its sides.", "आकार को उसकी भुजाओं से पहचानें।"),
            ("challenge", "stretch", "Which shape has 4 equal sides?", "किस आकार की 4 बराबर भुजाएँ हैं?",
             "square", "Compare properties of flat shapes.", "समतल आकारों के गुणों की तुलना करें।"),
        )),
    ),
    "math.measurement": _lab(
        "math.measurement", "mathematics", "Compare lengths", "लंबाई की तुलना करें",
        "Compare the on-screen lengths and select the one asked for.",
        "स्क्रीन पर दी गई लंबाइयों की तुलना करें और पूछा गया विकल्प चुनें।",
        (_o("short", "6 cm strip", "6 सेमी पट्टी", "scene_math_measure"),
         _o("middle", "10 cm strip", "10 सेमी पट्टी", "scene_math_measure"),
         _o("long", "14 cm strip", "14 सेमी पट्टी", "scene_math_measure")),
        tuple(_level(
            name, difficulty, prompt, hi,
            "Compare lengths using the same unit.", "एक ही इकाई से लंबाइयों की तुलना करें।",
            SelectionRule((answer,)),
        ) for name, difficulty, prompt, hi, answer in (
            ("easy", "beginner", "Choose the shortest strip.", "सबसे छोटी पट्टी चुनें।", "short"),
            ("steady", "intermediate", "Choose the longest strip.", "सबसे लंबी पट्टी चुनें।", "long"),
            ("challenge", "stretch", "Choose the strip that is 10 cm long.", "10 सेमी लंबी पट्टी चुनें।", "middle"),
        )),
    ),
    "science.floating_sinking": _lab(
        "science.floating_sinking", "science", "Float or sink?", "तैरेगा या डूबेगा?",
        "Place each virtual object in the group that matches its shown result.",
        "हर आभासी वस्तु को उसके दिखाए परिणाम वाले समूह में रखें।",
        (_o("leaf", "Leaf", "पत्ता", "plant_leaf"),
         _o("wood", "Wood block", "लकड़ी का टुकड़ा", "object_wood"),
         _o("stone", "Stone", "पत्थर", "stone"),
         _o("coin", "Coin", "सिक्का", "coin")),
        tuple(_level(
            name, difficulty, "Sort the objects as float or sink.",
            "वस्तुओं को तैरने या डूबने के समूह में रखें।",
            "Observe that different materials behave differently in this model.",
            "इस मॉडल में अलग-अलग वस्तुओं का व्यवहार देखें।",
            ClassificationRule(("float", "sink"), assignments),
        ) for name, difficulty, assignments in (
            ("easy", "beginner", (("leaf", "float"), ("stone", "sink"))),
            ("steady", "intermediate", (("leaf", "float"), ("wood", "float"),
                                       ("stone", "sink"))),
            ("challenge", "stretch", (("leaf", "float"), ("wood", "float"),
                                      ("stone", "sink"), ("coin", "sink"))),
        )),
    ),
    "science.magnets": _lab(
        "science.magnets", "science", "Explore a magnet", "चुंबक से जानें",
        "Sort the virtual objects by whether this model shows attraction.",
        "आभासी वस्तुओं को मॉडल में दिखे आकर्षण के अनुसार छाँटें।",
        (_o("paper_clip", "Steel paper clip", "स्टील की पेपर क्लिप", "object_metal"),
         _o("wood", "Wooden stick", "लकड़ी की छड़ी", "object_wood"),
         _o("iron_nail", "Iron nail", "लोहे की कील", "object_metal"),
         _o("plastic", "Plastic button", "प्लास्टिक का बटन", "object_plastic")),
        tuple(_level(
            name, difficulty, "Sort objects into attracted or not attracted.",
            "वस्तुओं को आकर्षित या आकर्षित नहीं समूह में रखें।",
            "Compare which sample objects are attracted in the simulation.",
            "सिमुलेशन में देखें कि कौन-सी वस्तुएँ आकर्षित होती हैं।",
            ClassificationRule(("attracted", "not_attracted"), assignments),
        ) for name, difficulty, assignments in (
            ("easy", "beginner", (("paper_clip", "attracted"), ("wood", "not_attracted"))),
            ("steady", "intermediate", (("paper_clip", "attracted"),
                                         ("iron_nail", "attracted"),
                                         ("plastic", "not_attracted"))),
            ("challenge", "stretch", (("paper_clip", "attracted"), ("iron_nail", "attracted"),
                                      ("wood", "not_attracted"), ("plastic", "not_attracted"))),
        )),
    ),
    "science.plant_growth": _lab(
        "science.plant_growth", "science", "Help a virtual seed grow", "आभासी बीज को बढ़ाएँ",
        "Tap the care conditions to see a simple plant-growth model.",
        "पौधे की सरल वृद्धि देखने के लिए देखभाल की स्थितियाँ छुएँ।",
        (_o("water", "Water", "पानी", "water_water"),
         _o("light", "Light", "रोशनी", "scene_science_sun"),
         _o("care", "Care", "देखभाल", "heart")),
        (
            _level("easy", "beginner", "What does a seed need in this model?",
                   "इस मॉडल में बीज को क्या चाहिए?",
                   "Explore care conditions in a plant model.", "पौधे के मॉडल में देखभाल की स्थितियाँ जानें।",
            RequirementRule(
                ("water",),
                ((0, "A seed rests in virtual soil.", "आभासी मिट्टी में बीज है।"),
                 (1, "The virtual seed begins to sprout.", "आभासी बीज अंकुरित होने लगा।")),
            )),
            _level("steady", "intermediate", "Select water and light.",
                   "पानी और रोशनी चुनें।",
                   "Connect more than one care condition with growth.", "वृद्धि को एक से अधिक देखभाल स्थितियों से जोड़ें।",
                   RequirementRule(
                       ("water", "light"),
                       ((0, "A seed rests in virtual soil.", "आभासी मिट्टी में बीज है।"),
                        (1, "The virtual seed begins to grow.", "आभासी बीज बढ़ने लगा।"),
                        (2, "A young virtual plant is growing.", "आभासी पौधा बढ़ रहा है।")),
                   )),
            _level("challenge", "stretch", "Select water, light, and care.",
                   "पानी, रोशनी और देखभाल चुनें।",
                   "Describe several helpful conditions in the model.", "मॉडल में सहायक स्थितियों का वर्णन करें।",
                   RequirementRule(
                       ("water", "light", "care"),
                       ((0, "A seed rests in virtual soil.", "आभासी मिट्टी में बीज है।"),
                        (1, "The virtual seed begins to grow.", "आभासी बीज बढ़ने लगा।"),
                        (2, "A young virtual plant is growing.", "आभासी पौधा बढ़ रहा है।"),
                        (3, "The virtual plant has received all three care conditions.",
                         "आभासी पौधे को देखभाल की तीनों स्थितियाँ मिलीं।")),
                   )),
        ),
    ),
    "science.water_cycle": _lab(
        "science.water_cycle", "science", "Arrange the water cycle", "जल चक्र सजाएँ",
        "Tap the stages in order, then check your sequence.",
        "चरणों को क्रम से छुएँ और फिर अपना क्रम जाँचें।",
        (_o("sun", "Sun warms water", "सूरज पानी गर्म करता है", "scene_science_sun"),
         _o("vapour", "Water vapour rises", "जलवाष्प ऊपर उठती है", "water_water"),
         _o("cloud", "Clouds form", "बादल बनते हैं", "scene_science_nature"),
         _o("rain", "Rain falls", "बारिश होती है", "water_water")),
        tuple(_level(
            name, difficulty, prompt, hi,
            "Put water-cycle stages in a simple sequence.", "जल चक्र के चरणों को सरल क्रम में रखें।",
            SequenceRule(sequence),
        ) for name, difficulty, prompt, hi, sequence in (
            ("easy", "beginner", "Arrange warming, clouds, and rain.",
             "गर्म होना, बादल और बारिश क्रम में रखें.", ("sun", "cloud", "rain")),
            ("steady", "intermediate", "Arrange all four water-cycle stages.",
             "जल चक्र के चारों चरण क्रम में रखें।", ("sun", "vapour", "cloud", "rain")),
            ("challenge", "stretch", "Arrange the stages from warming to rain.",
             "गर्म होने से बारिश तक चरण क्रम में रखें।", ("sun", "vapour", "cloud", "rain")),
        )),
    ),
    "science.light_shadows": _lab(
        "science.light_shadows", "science", "Explore light and shadows", "रोशनी और छाया देखें",
        "Choose the scene that matches the light and object positions.",
        "रोशनी और वस्तु की स्थिति से मेल खाता दृश्य चुनें।",
        (_o("light_left", "Light on the left", "बाईं ओर रोशनी", "shadow_left"),
         _o("light_right", "Light on the right", "दाईं ओर रोशनी", "shadow_right"),
         _o("shadow_right", "Shadow on the right", "दाईं ओर छाया", "shadow_right"),
         _o("shadow_left", "Shadow on the left", "बाईं ओर छाया", "shadow_left")),
        tuple(_level(
            name, difficulty, prompt, hi,
            "Relate a shadow's direction to the light source.", "छाया की दिशा को प्रकाश स्रोत से जोड़ें।",
            SelectionRule((answer,)),
        ) for name, difficulty, prompt, hi, answer in (
            ("easy", "beginner", "Light comes from the left. Where is the shadow?",
             "रोशनी बाईं ओर से है। छाया कहाँ होगी?", "shadow_right"),
            ("steady", "intermediate", "Light comes from the right. Where is the shadow?",
             "रोशनी दाईं ओर से है। छाया कहाँ होगी?", "shadow_left"),
            ("challenge", "stretch", "Move the light to the left. Choose the opposite side.",
             "रोशनी बाईं ओर करें। विपरीत दिशा चुनें।", "shadow_right"),
        )),
    ),
    "science.living_nonliving": _lab(
        "science.living_nonliving", "science", "Sort living and non-living", "सजीव और निर्जीव छाँटें",
        "Place each picture card in a living or non-living group.",
        "हर चित्र कार्ड को सजीव या निर्जीव समूह में रखें।",
        (_o("plant", "Plant", "पौधा", "plant_leaf"),
         _o("bird", "Bird", "चिड़िया", "animal_bird"),
         _o("rock", "Rock", "पत्थर", "stone"),
         _o("chair", "Chair", "कुर्सी", "chair")),
        tuple(_level(
            name, difficulty, "Sort the objects into living and non-living.",
            "वस्तुओं को सजीव और निर्जीव समूह में रखें।",
            "Classify familiar examples as living or non-living.", "जानी-पहचानी चीज़ों को सजीव या निर्जीव पहचानें।",
            ClassificationRule(("living", "non_living"), assignments),
        ) for name, difficulty, assignments in (
            ("easy", "beginner", (("plant", "living"), ("rock", "non_living"))),
            ("steady", "intermediate", (("plant", "living"), ("bird", "living"),
                                         ("rock", "non_living"))),
            ("challenge", "stretch", (("plant", "living"), ("bird", "living"),
                                      ("rock", "non_living"), ("chair", "non_living"))),
        )),
    ),
    "language.alphabet": _lab(
        "language.alphabet", "language", "Find the letter", "अक्षर पहचानें",
        "Look at the letter and tap its matching card.",
        "अक्षर देखें और उससे मेल खाता कार्ड छुएँ।",
        (_o("a", "A", "A", "letter_a"), _o("b", "B", "B", "letter_b"),
         _o("c", "C", "C", "letter_c"), _o("m", "M", "M", "letter_m")),
        tuple(_level(
            name, difficulty, f"Find the letter {letter}.", f"{letter} अक्षर खोजें।",
            "Recognize a printed letter.", "लिखित अक्षर पहचानें।",
            SelectionRule((letter.lower(),)),
        ) for name, difficulty, letter in (
            ("easy", "beginner", "A"), ("steady", "intermediate", "C"),
            ("challenge", "stretch", "M"),
        )),
    ),
    "language.word_construction": _lab(
        "language.word_construction", "language", "Build a word", "शब्द बनाएँ",
        "Tap the letters from first to last to spell the word.",
        "शब्द की वर्तनी बनाने के लिए अक्षरों को क्रम से छुएँ।",
        (_o("c", "C", "C", "letter_c"), _o("a", "A", "A", "letter_a"),
         _o("t", "T", "T", "letter_t"), _o("d", "D", "D", "letter_d"),
         _o("o", "O", "O", "letter_o"), _o("g", "G", "G", "letter_g"),
         _o("m", "M", "M", "letter_m"), _o("o2", "O", "O", "letter_o"),
         _o("n", "N", "N", "letter_n")),
        tuple(_level(
            name, difficulty, f"Arrange letters to spell {word.upper()}.",
            f"अक्षरों को सजाकर {word.upper()} बनाएँ।",
            "Build a familiar word from letters.", "अक्षरों से जाना-पहचाना शब्द बनाएँ।",
            SequenceRule({
                "cat": ("c", "a", "t"),
                "dog": ("d", "o", "g"),
                "moon": ("m", "o", "o2", "n"),
            }[word]),
        ) for name, difficulty, word in (
            ("easy", "beginner", "cat"), ("steady", "intermediate", "dog"),
            ("challenge", "stretch", "moon"),
        )),
    ),
    "language.sentence_arrangement": _lab(
        "language.sentence_arrangement", "language", "Arrange a sentence", "वाक्य सजाएँ",
        "Tap the word cards in an order that makes a sentence.",
        "शब्द कार्डों को ऐसे क्रम में छुएँ कि वाक्य बने।",
        tuple(_o(word, word, word, "letter_a") for word in
              ("Birds", "fly", "in", "the", "sky", "Children", "read", "books")),
        tuple(_level(
            name, difficulty, f"Arrange: {sentence}.", f"वाक्य सजाएँ: {sentence}।",
            "Arrange words to express a complete idea.", "पूरा विचार बताने के लिए शब्द सजाएँ।",
            SequenceRule(tuple(sentence.split())),
        ) for name, difficulty, sentence in (
            ("easy", "beginner", "Birds fly"),
            ("steady", "intermediate", "Birds fly in the sky"),
            ("challenge", "stretch", "Children read books"),
        )),
    ),
    "language.vocabulary_matching": _lab(
        "language.vocabulary_matching", "language", "Match words and pictures", "शब्द और चित्र मिलाएँ",
        "Tap one word and then its matching picture card.",
        "एक शब्द छुएँ और फिर उससे मेल खाता चित्र कार्ड छुएँ।",
        (_o("word_cat", "Cat", "बिल्ली", "word"),
         _o("picture_cat", "Cat picture", "बिल्ली का चित्र", "animal_cat"),
         _o("word_sun", "Sun", "सूरज", "scene_science_sun"),
         _o("picture_sun", "Sun picture", "सूरज का चित्र", "scene_science_sun"),
         _o("word_tree", "Tree", "पेड़", "child_tree"),
         _o("picture_tree", "Tree picture", "पेड़ का चित्र", "child_tree")),
        tuple(_level(
            name, difficulty, f"Match {count} word-picture pairs.",
            f"{count} शब्द-चित्र जोड़ियाँ मिलाएँ।",
            "Connect familiar words with matching pictures.", "जाने-पहचाने शब्दों को सही चित्रों से जोड़ें।",
            MatchingRule(pairs[:count]),
        ) for name, difficulty, count, pairs in (
            ("easy", "beginner", 1, (("word_cat", "picture_cat"),)),
            ("steady", "intermediate", 2, (("word_cat", "picture_cat"),
                                            ("word_sun", "picture_sun"))),
            ("challenge", "stretch", 3, (("word_cat", "picture_cat"),
                                         ("word_sun", "picture_sun"),
                                         ("word_tree", "picture_tree"))),
        )),
    ),
    "social.map_exploration": _lab(
        "social.map_exploration", "social_studies", "Explore a simple map", "सरल नक्शा देखें",
        "Read the map clue and select the matching place.",
        "नक्शे का संकेत पढ़ें और उससे मेल खाती जगह चुनें।",
        (_o("school", "School", "विद्यालय", "map_homes"),
         _o("park", "Park", "पार्क", "community_park"),
         _o("river", "River", "नदी", "water_water"),
         _o("home", "Home", "घर", "map_homes")),
        tuple(_level(
            name, difficulty, prompt, hi,
            "Use a simple clue to locate a place on a map.", "सरल संकेत से नक्शे पर जगह खोजें।",
            SelectionRule((answer,)),
        ) for name, difficulty, prompt, hi, answer in (
            ("easy", "beginner", "Find the place where children learn.",
             "वह जगह खोजें जहाँ बच्चे सीखते हैं।", "school"),
            ("steady", "intermediate", "Find the place with trees for play.",
             "खेलने के लिए पेड़ों वाली जगह खोजें।", "park"),
            ("challenge", "stretch", "Find the place shown by a flowing blue line.",
             "बहती नीली रेखा से दिखाई जगह खोजें।", "river"),
        )),
    ),
    "social.directions": _lab(
        "social.directions", "social_studies", "Choose a direction", "दिशा चुनें",
        "Use the compass picture and follow the direction clue.",
        "दिशा सूचक चित्र देखकर संकेत का पालन करें।",
        (_o("north", "North ↑", "उत्तर ↑", "line_vertical"),
         _o("south", "South ↓", "दक्षिण ↓", "line_vertical"),
         _o("east", "East →", "पूर्व →", "line_horizontal"),
         _o("west", "West ←", "पश्चिम ←", "line_horizontal")),
        tuple(_level(
            name, difficulty, prompt, hi,
            "Identify a direction using a simple compass.", "सरल दिशा सूचक से दिशा पहचानें।",
            SelectionRule((answer,)),
        ) for name, difficulty, prompt, hi, answer in (
            ("easy", "beginner", "Which arrow points north?", "कौन-सा तीर उत्तर दिखाता है?", "north"),
            ("steady", "intermediate", "Which arrow points east?", "कौन-सा तीर पूर्व दिखाता है?", "east"),
            ("challenge", "stretch", "If you face north, which way is east?", "उत्तर की ओर मुँह हो तो पूर्व किस ओर है?", "east"),
        )),
    ),
    "social.community_helpers": _lab(
        "social.community_helpers", "social_studies", "Meet community helpers", "समुदाय के सहायक पहचानें",
        "Match each helpful tool with the person who uses it.",
        "हर सहायक वस्तु को उसका उपयोग करने वाले व्यक्ति से मिलाएँ।",
        (_o("tool_stethoscope", "Stethoscope", "स्टेथोस्कोप", "community_help"),
         _o("helper_doctor", "Doctor", "डॉक्टर", "doctor"),
         _o("tool_book", "Books", "किताबें", "book"),
         _o("helper_teacher", "Teacher", "शिक्षक", "teacher"),
         _o("tool_hose", "Water hose", "पानी की नली", "water_water"),
         _o("helper_firefighter", "Firefighter", "दमकलकर्मी", "firefighter")),
        tuple(_level(
            name, difficulty, f"Match {count} helper pairs.",
            f"{count} सहायक जोड़ियाँ मिलाएँ।",
            "Connect community roles with familiar tools.", "समुदाय के कामों को जानी-पहचानी वस्तुओं से जोड़ें।",
            MatchingRule(pairs[:count]),
        ) for name, difficulty, count, pairs in (
            ("easy", "beginner", 1, (("tool_book", "helper_teacher"),)),
            ("steady", "intermediate", 2, (("tool_book", "helper_teacher"),
                                            ("tool_stethoscope", "helper_doctor"))),
            ("challenge", "stretch", 3, (("tool_book", "helper_teacher"),
                                         ("tool_stethoscope", "helper_doctor"),
                                         ("tool_hose", "helper_firefighter"))),
        )),
    ),
}


def get_lab(activity_id: str) -> LabConfig:
    try:
        return PRACTICAL_LABS[activity_id]
    except KeyError as error:
        raise ValueError(f"Unknown practical lab: {activity_id}") from error


def bind_lab(config: LabConfig, chapter_id: str, concept_id: str) -> LabConfig:
    if not chapter_id.strip() or not concept_id.strip():
        raise ValueError("A chapter and concept ID are required to bind a lab.")
    from dataclasses import replace

    return replace(config, chapter_id=chapter_id, concept_id=concept_id)


def validate_lab_config(config: LabConfig) -> None:
    if (not config.activity_id.strip() or config.subject not in {
        "mathematics", "science", "language", "social_studies",
    } or not config.title_en.strip() or not config.title_hi.strip()
            or not config.instructions_en.strip() or not config.instructions_hi.strip()
            or not config.safety_en.strip() or not config.safety_hi.strip()):
        raise ValueError("Lab configuration is missing required content.")
    ids = [item.object_id for item in config.objects]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Lab objects must have unique IDs.")
    if len(config.levels) != 3 or {
        level.difficulty for level in config.levels
    } != {"beginner", "intermediate", "stretch"}:
        raise ValueError("Each lab requires beginner, intermediate, and stretch levels.")
    known_ids = set(ids)
    for level in config.levels:
        rule = level.rule
        if not (level.prompt_en.strip() and level.prompt_hi.strip()
                and level.objective_en.strip() and level.objective_hi.strip()):
            raise ValueError("Every difficulty level requires bilingual instructions and objectives.")
        referenced: set[str]
        if isinstance(rule, (SelectionRule, CountRule, SequenceRule, RequirementRule)):
            values = (
                rule.expected_ids if isinstance(rule, SelectionRule)
                else rule.expected_order if isinstance(rule, SequenceRule)
                else rule.required_ids if isinstance(rule, RequirementRule)
                else rule.expected_ids
            )
            referenced = set(values)
            if not values or len(values) != len(referenced):
                raise ValueError("A lab rule must reference unique object IDs.")
            if isinstance(rule, SelectionRule) and not rule.multiple and len(values) != 1:
                raise ValueError("A single-selection rule must have one expected object.")
            if isinstance(rule, CountRule) and len(values) < 1:
                raise ValueError("A counting rule needs target objects.")
        elif isinstance(rule, ClassificationRule):
            referenced = {object_id for object_id, _ in rule.assignments}
            if not rule.categories or any(
                category not in rule.categories for _, category in rule.assignments
            ):
                raise ValueError("Classification rules reference unknown categories.")
        elif isinstance(rule, CalculationRule):
            if (not rule.operands or rule.operator not in {"+", "-", "+-", "×", "÷", "groups"}
                    or _calculate(rule.operands, rule.operator) != rule.expected):
                raise ValueError("Calculation rule has an invalid operation or result.")
            referenced = set()
        else:
            referenced = {item for pair in rule.pairs for item in pair}
            left = [pair[0] for pair in rule.pairs]
            right = [pair[1] for pair in rule.pairs]
            if (not rule.pairs or len(left) != len(set(left))
                    or len(right) != len(set(right))):
                raise ValueError("Matching pairs must be unique and non-empty.")
        if not referenced <= known_ids:
            raise ValueError("Lab rule references an unknown interactive object.")


def _calculate(operands: tuple[int, ...], operator: str) -> int:
    if operator == "+":
        return sum(operands)
    if operator == "-":
        if len(operands) != 2:
            raise ValueError("Subtraction requires two operands.")
        return operands[0] - operands[1]
    if operator == "+-":
        if len(operands) != 3:
            raise ValueError("Two-step addition and subtraction requires three operands.")
        return operands[0] + operands[1] - operands[2]
    if operator == "×":
        if len(operands) != 2:
            raise ValueError("Multiplication requires two operands.")
        return operands[0] * operands[1]
    if operator in {"÷", "groups"}:
        if len(operands) != 2 or operands[1] == 0:
            raise ValueError("Division requires two operands and a non-zero divisor.")
        return (operands[0] // operands[1] if operator == "÷"
                else operands[0] * operands[1])
    raise ValueError(f"Unsupported calculation operator: {operator}")


class Simulation:
    """Stateful, UI-independent simulator for all registered practical types."""

    def __init__(self, config: LabConfig, level_id: str = "easy",
                 language: str = "en"):
        if language not in {"en", "hi"}:
            raise ValueError(f"Unsupported lab language: {language}")
        validate_lab_config(config)
        self.config = config
        self.language = language
        self.set_level(level_id)

    def set_level(self, level_id: str) -> None:
        try:
            self.level = next(
                level for level in self.config.levels if level.level_id == level_id
            )
        except StopIteration as error:
            raise ValueError(f"Unknown level {level_id!r} for {self.config.activity_id}") from error
        self.reset()

    def reset(self) -> None:
        self.state = SimulationState()

    def tap(self, object_id: str) -> None:
        if self.state.completed:
            return
        if object_id not in {item.object_id for item in self.config.objects}:
            raise ValueError(f"Unknown lab object: {object_id}")
        rule = self.level.rule
        if isinstance(rule, ClassificationRule):
            return
        if isinstance(rule, SequenceRule):
            if object_id in self.state.order:
                self.state.order.remove(object_id)
            else:
                self.state.order.append(object_id)
        elif isinstance(rule, MatchingRule):
            ids = {item for pair in rule.pairs for item in pair}
            if object_id not in ids:
                raise ValueError(f"Object {object_id!r} is not part of this match level.")
            if object_id in {left for left, _ in rule.pairs}:
                self.state.first_match_id = object_id
            elif self.state.first_match_id is not None:
                self.match(self.state.first_match_id, object_id)
                self.state.first_match_id = None
        elif isinstance(rule, (CountRule, RequirementRule)) or (
            isinstance(rule, SelectionRule) and rule.multiple
        ):
            if object_id in self.state.selected_ids:
                self.state.selected_ids.remove(object_id)
            else:
                self.state.selected_ids.append(object_id)
        else:
            self.state.selected_ids[:] = [object_id]

    def place(self, object_id: str, category: str) -> None:
        if self.state.completed:
            return
        rule = self.level.rule
        if not isinstance(rule, ClassificationRule):
            raise ValueError("This lab does not use object sorting.")
        expected_objects = {item for item, _ in rule.assignments}
        if object_id not in expected_objects or category not in rule.categories:
            raise ValueError("Unknown object or category for this sorting activity.")
        self.state.placements[object_id] = category

    def set_answer(self, answer: int) -> None:
        if self.state.completed:
            return
        if not isinstance(self.level.rule, CalculationRule):
            raise ValueError("This lab does not use a numeric answer.")
        if isinstance(answer, bool) or not isinstance(answer, int):
            raise ValueError("A numeric answer must be an integer.")
        self.state.answer = answer

    def match(self, left_id: str, right_id: str) -> None:
        if self.state.completed:
            return
        rule = self.level.rule
        if not isinstance(rule, MatchingRule):
            raise ValueError("This lab does not use matching.")
        left_ids = {left for left, _ in rule.pairs}
        right_ids = {right for _, right in rule.pairs}
        if left_id not in left_ids or right_id not in right_ids:
            raise ValueError("Choose one configured item from each matching column.")
        self.state.matches[left_id] = right_id

    def submit(self) -> LabResult:
        if self.state.completed:
            return LabResult(True, True, self._correct_feedback(), self._expected_outcome())
        self.state.attempts += 1
        rule = self.level.rule
        complete = True
        correct = False
        if isinstance(rule, SelectionRule):
            complete = bool(self.state.selected_ids)
            correct = set(self.state.selected_ids) == set(rule.expected_ids)
        elif isinstance(rule, CountRule):
            complete = bool(self.state.selected_ids)
            correct = set(self.state.selected_ids) == set(rule.expected_ids)
        elif isinstance(rule, ClassificationRule):
            complete = set(self.state.placements) == {
                item for item, _ in rule.assignments
            }
            correct = complete and self.state.placements == dict(rule.assignments)
        elif isinstance(rule, SequenceRule):
            complete = bool(self.state.order)
            correct = tuple(self.state.order) == rule.expected_order
        elif isinstance(rule, CalculationRule):
            complete = self.state.answer is not None
            correct = self.state.answer == rule.expected
        elif isinstance(rule, RequirementRule):
            complete = bool(self.state.selected_ids)
            correct = set(rule.required_ids) <= set(self.state.selected_ids)
        else:
            expected_pairs = dict(rule.pairs)
            complete = set(self.state.matches) == set(expected_pairs)
            correct = complete and self.state.matches == expected_pairs
        self.state.completed = complete and correct
        self.state.feedback = (
            self._correct_feedback() if self.state.completed
            else self._retry_feedback()
        )
        return LabResult(
            self.state.completed,
            correct if complete else None,
            self.state.feedback,
            self._expected_outcome(),
        )

    def _correct_feedback(self) -> str:
        return (self.config.correct_en if self._english()
                else self.config.correct_hi)

    def _retry_feedback(self) -> str:
        return (self.config.retry_en if self._english()
                else self.config.retry_hi)

    def _english(self) -> bool:
        return self.language == "en"

    def _expected_outcome(self) -> str:
        rule = self.level.rule
        if isinstance(rule, CalculationRule):
            return str(rule.expected)
        if isinstance(rule, ClassificationRule):
            return ", ".join(f"{key}: {value}" for key, value in rule.assignments)
        if isinstance(rule, SequenceRule):
            return " → ".join(rule.expected_order)
        if isinstance(rule, MatchingRule):
            return ", ".join(f"{left} → {right}" for left, right in rule.pairs)
        return ", ".join(
            rule.expected_ids if isinstance(rule, (SelectionRule, CountRule))
            else rule.required_ids
        )

    def preview(self) -> str:
        rule = self.level.rule
        if not isinstance(rule, RequirementRule) or not rule.preview_stages:
            return ""
        applicable = [
            stage for stage in rule.preview_stages
            if stage[0] <= len(self.state.selected_ids)
        ]
        if not applicable:
            return ""
        stage = applicable[-1]
        return stage[1] if self.language == "en" else stage[2]


for _config in PRACTICAL_LABS.values():
    validate_lab_config(_config)
