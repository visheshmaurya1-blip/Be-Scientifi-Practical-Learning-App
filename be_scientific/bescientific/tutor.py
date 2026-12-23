"""Hints: always available offline, optionally enriched by the cloud LLM tutor."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .content import SKILLS
from .i18n import t


_QUESTION_WORDS = {
    "a", "an", "and", "are", "about", "can", "do", "does", "explain", "for",
    "give", "how", "i", "in", "is", "it", "me", "of", "please", "show", "tell",
    "help", "in", "into", "language", "on", "simple", "the", "this", "to", "using",
    "with", "words", "what", "when", "where", "which", "who", "why",
    "एक", "और", "कब", "कहाँ", "कौन", "क्या", "कैसे", "क्यों", "की", "का", "के",
    "को", "में", "मुझे", "बताइए", "बताओ", "है", "हैं", "होता", "समझाइए",
}
_ADULT_CONTENT_WORDS = {
    "adult", "boobs", "condom", "dick", "erotic", "fetish", "fuck", "genitals",
    "hentai", "masturbate", "masturbation", "naked", "nude", "nudes", "orgasm",
    "penis", "porn", "porno", "pornography", "pussy", "sex", "sexual", "sexting",
    "xxx", "अश्लील", "कामुक", "नग्न", "पोर्न", "संभोग", "सेक्स", "यौन",
}
TUTOR_MODES = (
    "explain",
    "teach_me",
    "word_meaning",
    "ask_anything",
    "practical_guide",
    "revision",
)


@dataclass(frozen=True)
class TutorContext:
    class_level: int
    course: Any
    lesson: Any
    structured_lesson: Any
    current_section: Any | None = None
    activity: Any | None = None

    @property
    def metadata(self) -> dict:
        return {
            "class_level": self.class_level,
            "subject_id": self.course.id,
            "subject": (
                self.course.title_hi if self.structured_lesson.language == "hi"
                else self.course.title_en
            ),
            "book": (
                self.course.book_hi if self.structured_lesson.language == "hi"
                else self.course.book_en
            ),
            "chapter_id": self.structured_lesson.chapter_id,
            "chapter": self.structured_lesson.title,
            "section_type": (
                self.current_section.section_type if self.current_section else None
            ),
            "section": (
                self.current_section.title if self.current_section else None
            ),
            "learning_objectives": self.structured_lesson.learning_objectives,
            "activity_ids": (self.activity.activity_id,) if self.activity else (),
        }


def build_chapter_context(
    class_level: int,
    courses: dict,
    course_id: str | None,
    lesson_id: str | None,
    structured_lesson,
    section_type: str | None = None,
    activity=None,
) -> TutorContext | None:
    """Bind tutor context to an exact catalog course, chapter, and section."""
    if course_id is None or lesson_id is None or structured_lesson is None:
        return None
    course = courses.get(course_id)
    if course is None:
        return None
    lesson = next(
        (item for item in course.lessons if item.id == lesson_id), None
    )
    if lesson is None or structured_lesson.lesson_id != lesson_id:
        return None
    section = next(
        (item for item in structured_lesson.sections
         if item.section_type == section_type),
        None,
    ) if section_type else None
    return TutorContext(
        class_level=class_level,
        course=course,
        lesson=lesson,
        structured_lesson=structured_lesson,
        current_section=section,
        activity=activity,
    )


def _short_sentences(text: str, limit: int = 3) -> tuple[str, ...]:
    sentences = tuple(
        part.strip() for part in re.split(r"(?<=[.!?।])\s+", text.strip())
        if part.strip()
    )
    return sentences[:limit]


def _response(mode: str, context: TutorContext | None, language: str,
              **fields) -> dict:
    return {
        "mode": mode,
        "language": language,
        "context": context.metadata if context else None,
        **fields,
    }


def respond_in_mode(
    mode: str,
    question: str,
    courses: dict,
    lang: str = "en",
    context: TutorContext | None = None,
) -> dict:
    """Return a short response grounded in bundled curriculum content only."""
    if mode not in TUTOR_MODES:
        raise ValueError(f"Unknown tutor mode: {mode}")
    if lang not in {"en", "hi"}:
        raise ValueError(f"Unsupported tutor language: {lang}")
    question = question.strip()
    if question and question_refusal_reason(question):
        return _response(
            mode, context, lang,
            kind="refusal",
            text=(
                "I can't help with that topic. Please ask about a school lesson."
                if lang == "en"
                else "मैं इस विषय में मदद नहीं कर सकता। कृपया किसी स्कूल के पाठ के बारे में पूछें।"
            ),
            sources=(),
        )

    if mode == "ask_anything":
        if not question:
            return _response(
                mode, context, lang, kind="unavailable",
                text=("Ask a question about this class's lessons."
                      if lang == "en" else "इस कक्षा के पाठों के बारे में प्रश्न पूछें।"),
                sources=(),
            )
        selected_courses = courses
        preferred_lesson_id = None
        course_id = None
        if context is not None:
            selected_courses = {context.course.id: context.course}
            preferred_lesson_id = context.lesson.id
            course_id = context.course.id
        result = answer_question(
            question,
            selected_courses,
            lang=lang,
            course_id=course_id,
            preferred_lesson_id=preferred_lesson_id,
        )
        if result is None or (
            context is not None and result["lesson_id"] != context.lesson.id
        ):
            return _response(
                mode, context, lang, kind="unavailable",
                text=(
                    "I couldn't find that in the selected lesson. Try a question about its explanation or activity."
                    if lang == "en"
                    else "चुने हुए पाठ में यह जानकारी नहीं मिली। इसकी व्याख्या या गतिविधि के बारे में पूछें।"
                ),
                sources=(),
            )
        sentences = _short_sentences(
            f"{result['focus']} {result['explanation']}"
        )
        return _response(
            mode,
            context,
            lang,
            kind="answer",
            text=" ".join(sentences),
            chapter=result["chapter"],
            sources=(result["source_url"],),
        )

    if context is None:
        return _response(
            mode, None, lang, kind="unavailable",
            text=(
                "Choose a chapter first so I can use its lesson."
                if lang == "en" else "पाठ की सामग्री के लिए पहले एक अध्याय चुनें।"
            ),
            sources=(),
        )

    source = context.structured_lesson
    english = lang == "en"
    lesson_text = context.lesson.hi if not english else context.lesson.en

    if mode == "explain":
        if context.current_section and (
            context.current_section.section_type == "assessment"
        ):
            return _response(
                mode, context, lang, kind="lesson_explanation",
                text=(
                    "Try answering the check first. I can explain the lesson without giving away its answer."
                    if english
                    else "पहले जाँच प्रश्न का उत्तर सोचें। मैं उत्तर बताए बिना पाठ समझा सकता हूँ।"
                ),
                objective=(
                    source.learning_objectives[0]
                    if source.learning_objectives else ""
                ),
                sources=(),
            )
        sections = (
            (context.current_section,) if context.current_section
            else tuple(
                section for section in source.sections
                if section.section_type in {"introduction", "theory",
                                            "concept_explanation"}
            )
        )
        text = " ".join(
            section.content for section in sections if section.content.strip()
        ) or (lesson_text.focus + " " + lesson_text.learn)
        return _response(
            mode, context, lang, kind="lesson_explanation",
            text=" ".join(_short_sentences(text)),
            objective=source.learning_objectives[0] if source.learning_objectives else "",
            sources=(context.course.source_url,),
        )

    if mode == "teach_me":
        examples = tuple(
            section.content for section in source.sections
            if section.section_type == "real_life_example"
        )
        demonstrations = tuple(
            section.content for section in source.sections
            if section.section_type in {"experiment", "activity"}
        )
        question_text = next(
            (section.content for section in source.sections
             if section.section_type == "quiz"),
            lesson_text.check,
        )
        return _response(
            mode, context, lang, kind="guided_lesson",
            explanation=" ".join(_short_sentences(lesson_text.learn)),
            example=" ".join(_short_sentences(examples[0])) if examples else "",
            demonstration=(
                " ".join(_short_sentences(demonstrations[0]))
                if demonstrations else ""
            ),
            question=question_text,
            answer=None,
            encouragement=(
                "Take your time. You can try again."
                if english else "आराम से सोचें। आप फिर से प्रयास कर सकते हैं।"
            ),
            sources=(context.course.source_url,),
        )

    if mode == "word_meaning":
        if not question:
            return _response(
                mode, context, lang, kind="unavailable",
                text=(
                    "Type a word from this lesson."
                    if english else "इस पाठ का कोई शब्द लिखें।"
                ),
                sources=(),
            )
        word = question.casefold().strip(" ?!.।")
        for section in source.sections:
            title = section.title.strip()
            if not title.casefold().startswith(
                ("definition", "meaning", "परिभाषा", "अर्थ")
            ):
                continue
            title_word = re.split(r"[:—-]", title, maxsplit=1)
            if len(title_word) > 1 and title_word[1].strip().casefold() == word:
                return _response(
                    mode, context, lang, kind="word_meaning",
                    word=question, meaning=section.content,
                    example="", sources=(context.course.source_url,),
                )
        source_text = " ".join(
            section.content for section in source.sections
        )
        if word and word in source_text.casefold():
            return _response(
                mode, context, lang, kind="word_context",
                word=question,
                meaning=(
                    "A simple definition for this word is not included in the lesson guide."
                    if english
                    else "इस पाठ-मार्गदर्शिका में इस शब्द की सरल परिभाषा नहीं दी गई है।"
                ),
                example=next(
                    (section.content for section in source.sections
                     if word in section.content.casefold()),
                    "",
                ),
                sources=(context.course.source_url,),
            )
        return _response(
            mode, context, lang, kind="unavailable",
            text=(
                "I couldn't find this word in the selected lesson."
                if english else "चुने हुए पाठ में यह शब्द नहीं मिला।"
            ),
            sources=(),
        )

    if mode == "practical_guide":
        if context.activity is None:
            activity_section = next(
                (section.content for section in source.sections
                 if section.section_type in {"activity", "real_life_example"}),
                lesson_text.activity,
            )
            return _response(
                mode, context, lang, kind="observation_guide",
                steps=(activity_section,),
                materials=(),
                safety=(
                    "Choose a safe example. Ask an adult before handling unfamiliar objects."
                    if english
                    else "सुरक्षित उदाहरण चुनें। अनजान वस्तुओं को छूने से पहले वयस्क से पूछें।"
                ),
                expected_outcome=None,
                sources=(context.course.source_url,),
            )
        step = context.activity.instructions
        if context.activity.interactive_objects:
            choice_instruction = (
                "Choose the object you think fits. Then check your choice."
                if english else "अपनी समझ से सही वस्तु चुनें। फिर अपना चुनाव जाँचें।"
            )
            steps = (step, choice_instruction)
        else:
            steps = (step,)
        return _response(
            mode, context, lang, kind="practical_guide",
            steps=steps,
            materials=context.activity.materials,
            safety=context.activity.safety_instructions,
            expected_outcome=None,
            activity_id=context.activity.activity_id,
            sources=(context.course.source_url,),
        )

    if mode == "revision":
        questions = tuple(
            section.content for section in source.sections
            if section.section_type in {"quiz", "revision"}
        )
        if not questions:
            questions = (lesson_text.check,) if lesson_text.check else ()
        if not questions:
            return _response(
                mode, context, lang, kind="unavailable",
                text=(
                    "There are no revision questions in this lesson guide yet."
                    if english else "इस पाठ-मार्गदर्शिका में अभी दोहराव के प्रश्न नहीं हैं।"
                ),
                sources=(),
            )
        return _response(
            mode, context, lang, kind="revision_questions",
            questions=questions[:3],
            answers=None,
            encouragement=(
                "Try answering before you ask to see the lesson explanation."
                if english else "व्याख्या देखने से पहले स्वयं उत्तर देने का प्रयास करें।"
            ),
            sources=(context.course.source_url,),
        )

    raise ValueError(f"Unsupported tutor mode: {mode}")


def _words(text: str) -> set[str]:
    return {
        word for word in re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)
        if word not in _QUESTION_WORDS and len(word) > 1
    }


def question_refusal_reason(question: str) -> str | None:
    """Return a safety category before any curriculum response is considered."""
    words = set(re.findall(r"[^\W_]+", question.casefold(), flags=re.UNICODE))
    return "adult_content" if words & _ADULT_CONTENT_WORDS else None


def answer_question(
    question: str,
    courses: dict,
    lang: str = "en",
    course_id: str | None = None,
    preferred_lesson_id: str | None = None,
) -> dict | None:
    """Find a relevant lesson and answer from its bundled study guide."""
    if question_refusal_reason(question):
        return None
    query_words = _words(question)
    if not query_words:
        return None

    matches = []
    for course in courses.values():
        if course_id is not None and course.id != course_id:
            continue
        for lesson in course.lessons:
            text = lesson.hi if lang == "hi" else lesson.en
            chapter = lesson.chapter_hi if lang == "hi" else lesson.chapter_en
            key_words = _words(f"{chapter} {text.focus}")
            content_words = _words(
                f"{chapter} {text.focus} {text.learn} {text.activity} {text.check}"
            )
            matching_words = query_words & content_words
            strong_matches = query_words & key_words
            if not matching_words:
                continue
            score = len(matching_words) + 2 * len(strong_matches)
            if lesson.id == preferred_lesson_id:
                score += 1
            matches.append((
                score,
                len(matching_words) / len(query_words),
                len(matching_words),
                course,
                lesson,
                text,
                chapter,
                bool(strong_matches),
            ))

    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
    score, coverage, matched_count, course, lesson, text, chapter, has_strong_match = matches[0]
    if len(query_words) == 1:
        if not has_strong_match:
            return None
    elif not (
        (has_strong_match and len(query_words) <= 2 and coverage >= 0.5)
        or (matched_count >= 2 and coverage >= 0.67 and score >= 2)
    ):
        return None

    return {
        "course_id": course.id,
        "lesson_id": lesson.id,
        "course_title": course.title_hi if lang == "hi" else course.title_en,
        "book_title": course.book_hi if lang == "hi" else course.book_en,
        "chapter": chapter,
        "focus": text.focus,
        "explanation": text.learn,
        "activity": text.activity,
        "check": text.check,
        "answer": text.answer,
        "source_url": (
            course.source_url_hi if lang == "hi" and course.source_url_hi
            else course.source_url
        ),
    }


def local_hint(skill_id: str, lang: str) -> str:
    """Cached, pre-authored hint - works with no connection."""
    return t(SKILLS[skill_id].hint_key, lang)


def explanation(skill_id: str, lang: str) -> str:
    return t(SKILLS[skill_id].explain_key, lang)


def cloud_hint(base_url: str, skill_id: str, question_id: str, lang: str, attempt: int,
               api_key: str | None = None, post=None, timeout: float = 3.0) -> str | None:
    """Ask the backend LLM tutor for a hint. Returns None on any failure so callers
    fall back to `local_hint` - the learner is never blocked by the network."""
    try:
        if post is None:
            import requests
            post = requests.post
        headers = {"X-API-Key": api_key} if api_key else {}
        r = post(f"{base_url.rstrip('/')}/v1/tutor/hint",
                 json={"skill_id": skill_id, "question_id": question_id, "lang": lang, "attempt": attempt},
                 headers=headers, timeout=timeout)
        if r.status_code == 200:
            return r.json().get("hint") or None
    except Exception:
        pass
    return None
