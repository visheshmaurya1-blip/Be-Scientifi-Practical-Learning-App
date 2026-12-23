"""KivyMD 2 screens for the unified desktop app."""
from __future__ import annotations

from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.progressindicator import MDLinearProgressIndicator
from kivymd.uix.screen import MDScreen
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from bescientific import tutor
from bescientific.backend_bridge import fetch_curriculum, platform_health
from bescientific.content import (CLASS_LEVELS, EXPERIMENTS, SKILLS, SUBJECTS,
                                  experiments_for_class, pick_question)
from bescientific.game import ALL_BADGES, AnswerResult, QuizSession, level_for_xp
from bescientific.i18n import LANGS
from bescientific.lesson_engine import (ACTIVITY_TEMPLATES,
                                        build_lesson_experience,
                                        validate_activity_response)
from bescientific.labs.models import MODELS
from bescientific.labs.practical import bind_lab, get_lab
from bescientific.labs.views import LabView
from bescientific.speech import (pause_speaking, repeat_speaking, resume_speaking,
                                  speak, speech_controller)
from bescientific.ui.theme import font_for_fields, lang_label
from navigation.routes import (BOOKS, HOME, LAB, PROFILE, PROGRESS, QUIZ, READER,
                               LEARNING_MAP, REWARDS, SCIENCE, STUDY, TEACHER,
                               TUTOR, WELCOME)
from .components import (PASTELS, AchievementBadge, BookCover, BookCoverArt,
                        BookOpeningOverlay, BottomNavigationBar, ChapterCard,
                        FlipLayer, PressableCard, PrimaryButton, ProgressCard,
                        RoundedPanel, StudentAvatar, SubjectCard, TutorButton)
from .practical_lab import VirtualPracticalLab
from .scenery import LOGO_IMAGE, ScenicBackground
from .visuals import LearningSymbol, VirtualObjectIcon

TEXT_COLOR = (0.08, 0.15, 0.13, 1)


def _app():
    return MDApp.get_running_app()


def _label(text, size="16sp", **kw):
    kw.setdefault("theme_text_color", "Custom")
    kw.setdefault("text_color", TEXT_COLOR)
    kw.setdefault("theme_font_size", "Custom")
    font_name = font_for_fields()
    if font_name:
        kw.setdefault("font_name", font_name)
    requested_size = float(size.removesuffix("sp"))
    readable_size = max(16, requested_size)
    if Window.width and Window.width < dp(360) and readable_size > 20:
        readable_size = 20
    return MDLabel(text=text, adaptive_height=True, font_size=sp(readable_size), **kw)


def _button(text, callback, style="filled"):
    return PrimaryButton(text, callback, style=style, size_hint_x=1, height=dp(52))


class ResponsiveGrid(GridLayout):
    def __init__(self, compact_columns: int, wide_columns: int, **kwargs):
        self.compact_columns = compact_columns
        self.wide_columns = wide_columns
        super().__init__(cols=compact_columns, size_hint_y=None, **kwargs)
        self.bind(minimum_height=self.setter("height"), width=self._update_columns)

    def _update_columns(self, _instance, width):
        columns = self.wide_columns if width >= dp(600) else self.compact_columns
        if self.cols != columns:
            self.cols = columns


def _scroll_col():
    scroll = ScrollView()
    col = MDBoxLayout(
        orientation="vertical", adaptive_height=True, spacing=dp(12),
        padding=(dp(10), dp(10), dp(10), dp(92)))
    scroll.add_widget(col)
    return scroll, col


class LearningPanel(RoundedPanel):
    pass


class LearningCard(PressableCard):
    def __init__(self, **kwargs):
        kwargs.setdefault("fill_color", (1, 1, 1, 0.97))
        kwargs.setdefault("border_color", (0.88, 0.90, 0.92, 1))
        super().__init__(**kwargs)


class BaseScreen(MDScreen):
    title = ""
    back_to = None

    def __init__(self, **kw):
        super().__init__(**kw)
        self.scenery = ScenicBackground()
        self.scenery.size_hint = (1, 1)
        self.scenery.pos_hint = {"x": 0, "y": 0}
        self.scenery.opacity = 1
        self.add_widget(self.scenery)
        self.layout = MDBoxLayout(
            orientation="vertical", size_hint=(1, 1),
            spacing=dp(4), padding=dp(8))
        self.layout.pos_hint = {"x": 0, "y": 0}
        self.layout.opacity = 1
        self.add_widget(self.layout)

    def on_pre_enter(self, *_):
        self.scenery.start()
        a = _app()
        self.layout.clear_widgets()
        header = LearningPanel(
            orientation="horizontal", adaptive_height=True, size_hint_y=None,
            height=dp(68), spacing=dp(10), padding=dp(10),
            fill_color=(1, 1, 1, 0.98))
        if self.back_to:
            header.add_widget(_button(a.tr("back"), lambda: a.go(self.back_to, "right"), "text"))
        if LOGO_IMAGE:
            header.add_widget(Image(
                source=str(LOGO_IMAGE), fit_mode="contain",
                size_hint=(None, None), size=(dp(44), dp(44))))
        else:
            header.add_widget(LearningSymbol(
                kind="brand", size_hint=(None, None), size=(dp(44), dp(44))))
        header.add_widget(_label(self._title(), "22sp", bold=True))
        self.layout.add_widget(header)
        body = LearningPanel(
            orientation="vertical", padding=dp(8), spacing=dp(8),
            fill_color=(0.97, 0.98, 0.97, 0.92))
        self.layout.add_widget(body)
        self.build_content(body)
        if a.student_id:
            labels = (
                ("होम" if a.lang == "hi" else "Home",
                 self.name == HOME, lambda: a.go(HOME)),
                ("किताबें" if a.lang == "hi" else "Books",
                 self.name in (BOOKS, STUDY, READER), lambda: a.go(BOOKS)),
                ("गतिविधियाँ" if a.lang == "hi" else "Activities",
                 self.name in (SCIENCE, LAB, QUIZ), lambda: a.go(SCIENCE)),
                ("ट्यूटर" if a.lang == "hi" else "Tutor",
                 self.name == TUTOR, a.open_tutor),
                ("प्रोफ़ाइल" if a.lang == "hi" else "Profile",
                 self.name == PROFILE, lambda: a.go(PROFILE)),
            )
            self.layout.add_widget(BottomNavigationBar(labels))
        if a.student_id and not hasattr(self, "tutor_button"):
            self.tutor_button = TutorButton(a.open_tutor)
            self.add_widget(self.tutor_button)

    def on_leave(self, *_):
        self.scenery.stop()

    def _title(self):
        return _app().tr("app_title")

    def build_content(self, box):
        raise NotImplementedError


class WelcomeScreen(BaseScreen):
    def build_content(self, box):
        a = _app()
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(Image(
            source=str(LOGO_IMAGE), fit_mode="contain",
            size_hint=(1, None), height=dp(170)))
        col.add_widget(_label(a.tr("welcome"), "20sp"))
        row = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        for code in LANGS:
            row.add_widget(_button(lang_label(code), lambda c=code: self._set_lang(c),
                                   "filled" if a.lang == code else "outlined"))
        col.add_widget(row)
        for s in a.db.list_students():
            col.add_widget(_button(f"{s['name']}  (Class {s['class_level']})",
                                   lambda sid=s["id"]: a.login(sid)))
        font_name = font_for_fields()
        hint_kwargs = {"font_name": font_name} if font_name else {}
        field_kwargs = {"font_name": font_name} if font_name else {}
        self.name_field = MDTextField(
            MDTextFieldHintText(text=a.tr("your_name"), **hint_kwargs),
            mode="outlined", **field_kwargs)
        self.class_field = MDTextField(
            MDTextFieldHintText(text=a.tr("class_level"), **hint_kwargs),
            mode="outlined", **field_kwargs)
        col.add_widget(self.name_field)
        chips = ResponsiveGrid(compact_columns=3, wide_columns=6, spacing=dp(6))
        for n in CLASS_LEVELS:
            chips.add_widget(_button(a.tr("class_chip", n=n), lambda n=n: self._pick_class(n), "tonal"))
        col.add_widget(chips)
        col.add_widget(self.class_field)
        self.error = _label("", "14sp")
        col.add_widget(self.error)
        col.add_widget(_button(a.tr("start"), self._create))

    def _pick_class(self, n):
        self.class_field.text = str(n)

    def _set_lang(self, code):
        _app().set_lang(code)
        self.on_pre_enter()

    def _create(self):
        a = _app()
        name = (self.name_field.text or "").strip()
        if not name:
            self.error.text = a.tr("invalid_name")
            return
        try:
            level = int((self.class_field.text or "").strip())
            sid = a.db.create_student(name, level, a.lang)
        except ValueError:
            self.error.text = a.tr("invalid_class")
            return
        a.login(sid)
        a.request_sync()


class HomeScreen(BaseScreen):
    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        stats = a.db.get_stats(a.student_id)
        class_level = student["class_level"]
        def catalog_for(grade):
            return a.db.study_courses(grade)

        course_catalog = catalog_for(class_level)
        scroll, col = _scroll_col()
        box.add_widget(scroll)

        hero = LearningPanel(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(116),
            spacing=dp(14),
            padding=dp(14),
            fill_color=(0.88, 0.95, 1.0, 1),
            border_color=(0.77, 0.87, 0.96, 1),
        )
        hero.add_widget(StudentAvatar(student["name"], size=dp(78)))
        welcome = MDBoxLayout(
            orientation="vertical",
            spacing=dp(4),
            adaptive_height=True,
            pos_hint={"center_y": 0.5},
        )
        welcome.add_widget(_label(a.tr("hello", name=student["name"]), "22sp", bold=True))
        welcome.add_widget(_label(
            a.tr("class_chip", n=class_level) + "  ·  " +
            ("तुम्हारी सीखने की जगह" if a.lang == "hi" else "Your learning space"),
            "14sp",
            color=(0.29, 0.39, 0.48, 1),
        ))
        hero.add_widget(welcome)
        col.add_widget(hero)

        today_count = a.db.completed_lessons_today(a.student_id)
        goal = 1
        col.add_widget(ProgressCard(
            "आज का सीखने का लक्ष्य" if a.lang == "hi" else "Today's learning goal",
            f"{min(today_count, goal)} / {goal} " +
            ("पाठ पूरा" if a.lang == "hi" else "chapter complete"),
            "एक पाठ पूरा करके आज का लक्ष्य हासिल करें।" if a.lang == "hi"
            else "Finish one chapter to reach today's goal.",
            fill_color=(0.91, 0.97, 0.91, 1),
            progress=min(100, today_count * 100 / goal),
        ))

        recent = a.db.recent_lessons(a.student_id, limit=3)
        col.add_widget(_label(
            "सीखना जारी रखें" if a.lang == "hi" else "Continue learning",
            "19sp", bold=True))
        if recent:
            latest = recent[0]
            latest_catalog = catalog_for(latest["class_level"])
            latest_course = latest_catalog.get(latest["course_id"])
            latest_lesson = next(
                (lesson for lesson in latest_course.lessons
                 if lesson.id == latest["lesson_id"]),
                None,
            ) if latest_course else None
            if latest_course and latest_lesson:
                chapter = latest_lesson.chapter_hi if a.lang == "hi" else latest_lesson.chapter_en
                title = latest_course.title_hi if a.lang == "hi" else latest_course.title_en
                col.add_widget(ChapterCard(
                    chapter,
                    (f"कक्षा {latest['class_level']} · " if a.lang == "hi" else
                     f"Class {latest['class_level']} · ") + title +
                    ("  ·  जारी रखें" if a.lang == "hi" else "  ·  Pick up where you left off"),
                    lambda c=latest_course, lesson=latest_lesson:
                    a.open_study_material(c.id, lesson.id, latest["class_level"]),
                    completed=latest["status"] == "completed",
                ))
        else:
            col.add_widget(PrimaryButton(
                "पहली किताब चुनें" if a.lang == "hi" else "Choose your first book",
                lambda: a.go(BOOKS),
                style="tonal",
                size_hint_x=1,
            ))

        col.add_widget(_label(
            "हाल ही में खोले गए पाठ" if a.lang == "hi" else "Recently opened chapters",
            "19sp", bold=True))
        shown_recent = 0
        for item in recent:
            item_catalog = catalog_for(item["class_level"])
            course = item_catalog.get(item["course_id"])
            lesson = next(
                (candidate for candidate in course.lessons
                 if candidate.id == item["lesson_id"]),
                None,
            ) if course else None
            if course is None or lesson is None:
                continue
            chapter = lesson.chapter_hi if a.lang == "hi" else lesson.chapter_en
            course_title = course.title_hi if a.lang == "hi" else course.title_en
            col.add_widget(ChapterCard(
                chapter,
                (f"कक्षा {item['class_level']} · " if a.lang == "hi" else
                 f"Class {item['class_level']} · ") + course_title +
                ("  ·  पूरा" if a.lang == "hi" and item["status"] == "completed"
                                else "  ·  शुरू करें" if a.lang == "hi"
                                else "  ·  Completed" if item["status"] == "completed"
                                else "  ·  Continue"),
                lambda c=course, lesson=lesson, grade=item["class_level"]:
                a.open_study_material(c.id, lesson.id, grade),
                completed=item["status"] == "completed",
            ))
            shown_recent += 1
        if not shown_recent:
            col.add_widget(_label(
                "अध्याय खोलने के बाद वे यहाँ दिखेंगे।" if a.lang == "hi"
                else "Chapters you open will appear here.",
                "14sp",
                color=(0.34, 0.42, 0.48, 1),
            ))

        col.add_widget(_label(
            "तुम्हारी प्रगति" if a.lang == "hi" else "Your progress",
            "19sp", bold=True))
        progress_row = ResponsiveGrid(
            compact_columns=1, wide_columns=3, spacing=dp(8))
        progress_row.add_widget(ProgressCard(
            "XP", str(stats["xp"]),
            "Level " + str(level_for_xp(stats["xp"])),
            fill_color=(0.92, 0.91, 1, 1),
        ))
        progress_row.add_widget(ProgressCard(
            "Coins" if a.lang == "en" else "सिक्के",
            str(stats["coins"]),
            "Keep learning!" if a.lang == "en" else "सीखते रहें!",
            fill_color=(1.0, 0.95, 0.83, 1),
        ))
        progress_row.add_widget(ProgressCard(
            "दिनों की लय" if a.lang == "hi" else "Daily streak",
            str(a.db.learning_streak(a.student_id)),
            "days" if a.lang == "en" else "दिन",
            fill_color=(1.0, 0.91, 0.89, 1),
        ))
        col.add_widget(progress_row)

        col.add_widget(_label(
            "उपलब्धियाँ" if a.lang == "hi" else "Achievements",
            "19sp", bold=True))
        badges = ResponsiveGrid(compact_columns=2, wide_columns=3, spacing=dp(8))
        earned = set(stats["badges"])
        for badge_id in ALL_BADGES:
            badges.add_widget(AchievementBadge(
                a.tr(f"badge_{badge_id}"),
                unlocked=badge_id in earned,
            ))
        col.add_widget(badges)

        col.add_widget(_label(
            "तुम्हारे विषय" if a.lang == "hi" else "Your subjects",
            "19sp", bold=True))
        subjects = ResponsiveGrid(compact_columns=2, wide_columns=3, spacing=dp(10))
        for index, course in enumerate(course_catalog.values()):
            title = course.title_hi if a.lang == "hi" else course.title_en
            book = course.book_hi if a.lang == "hi" else course.book_en
            lesson_word = "पाठ" if a.lang == "hi" else "lessons"
            subjects.add_widget(SubjectCard(
                title,
                f"{book}  ·  {len(course.lessons)} {lesson_word}",
                course.id,
                lambda c=course: a.open_study_material(c.id),
                fill_color=PASTELS[index % len(PASTELS)],
            ))
        if not any(course_id in course_catalog for course_id in ("science", "world")):
            subjects.add_widget(SubjectCard(
                "विज्ञान / ईवीएस" if a.lang == "hi" else "Science / EVS",
                "विज्ञान प्रश्नोत्तरी और प्रयोग" if a.lang == "hi"
                else "Science quizzes and activities",
                "science",
                lambda: a.go(SCIENCE),
                fill_color=PASTELS[len(course_catalog) % len(PASTELS)],
            ))
        col.add_widget(subjects)

        row = ResponsiveGrid(compact_columns=1, wide_columns=3, spacing=dp(8))
        row.add_widget(_button(a.tr("my_progress"), lambda: a.go(PROGRESS), "tonal"))
        row.add_widget(_button(
            "सीखने का नक्शा" if a.lang == "hi" else "Learning map",
            lambda: a.go(LEARNING_MAP), "tonal"))
        row.add_widget(_button(
            "मेरे पुरस्कार" if a.lang == "hi" else "Rewards",
            lambda: a.go(REWARDS), "tonal"))
        row.add_widget(_button(a.tr("teacher_view"), lambda: a.go(TEACHER), "tonal"))
        col.add_widget(row)
        col.add_widget(_button(a.tr("switch_student"), a.logout, "text"))
        self.sync_label = _label("")
        col.add_widget(self.sync_label)
        if a.sync_enabled:
            col.add_widget(_button(a.tr("sync_now"), lambda: a.request_sync(True), "text"))
        self.refresh_sync_label()

    def refresh_sync_label(self, message: str | None = None):
        a = _app()
        if not hasattr(self, "sync_label"):
            return
        if message:
            self.sync_label.text = message
        else:
            n = a.db.pending_counts()
            self.sync_label.text = a.tr("sync_pending", n=n) if n else a.tr("sync_done")


class BooksScreen(BaseScreen):
    back_to = HOME

    def __init__(self, **kw):
        super().__init__(**kw)
        self.selected_class: int | None = None

    def _title(self):
        return "मेरी किताबें" if _app().lang == "hi" else "My books"

    def _catalog(self, class_level):
        return _app().db.study_courses(class_level)

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = self.selected_class or a.current_books_class or student["class_level"]
        self.selected_class = class_level
        a.current_books_class = class_level
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(
            "कक्षा चुनें" if a.lang == "hi" else "Choose a class",
            "18sp", bold=True))
        classes = ResponsiveGrid(compact_columns=3, wide_columns=6, spacing=dp(6))
        for grade in CLASS_LEVELS:
            classes.add_widget(_button(
                f"कक्षा {grade}" if a.lang == "hi" else f"Class {grade}",
                lambda value=grade: self._select_class(value),
                "filled" if grade == class_level else "outlined",
            ))
        col.add_widget(classes)

        recent_books = a.db.recent_books(a.student_id, limit=3)
        col.add_widget(_label(
            "हाल ही में खोली गई किताबें" if a.lang == "hi" else "Recently opened books",
            "18sp", bold=True))
        recent_row = ResponsiveGrid(compact_columns=1, wide_columns=3, spacing=dp(8))
        for recent in recent_books:
            recent_catalog = self._catalog(recent["class_level"])
            course = recent_catalog.get(recent["course_id"])
            if course is None:
                continue
            book = course.book_hi if a.lang == "hi" else course.book_en
            title = course.title_hi if a.lang == "hi" else course.title_en
            recent_row.add_widget(ChapterCard(
                book,
                (f"कक्षा {recent['class_level']} · {title}" if a.lang == "hi"
                 else f"Class {recent['class_level']} · {title}"),
                lambda c=course, grade=recent["class_level"]: self._open_book(c, grade),
            ))
        if not recent_row.children:
            recent_row.add_widget(_label(
                "खोली गई किताबें यहाँ दिखाई देंगी।" if a.lang == "hi"
                else "Books you open will appear here.",
                "14sp", color=(0.34, 0.42, 0.48, 1),
            ))
        col.add_widget(recent_row)

        catalog = self._catalog(class_level)
        col.add_widget(_label(
            f"कक्षा {class_level} की किताबें" if a.lang == "hi"
            else f"Class {class_level} books",
            "18sp", bold=True))
        subjects = ResponsiveGrid(compact_columns=2, wide_columns=3, spacing=dp(10))
        for index, course in enumerate(catalog.values()):
            title = course.title_hi if a.lang == "hi" else course.title_en
            book = course.book_hi if a.lang == "hi" else course.book_en
            progress = a.db.book_progress(a.student_id, course.id, class_level)
            subjects.add_widget(BookCover(
                book_title=book,
                subject_title=title,
                class_level=class_level,
                kind=course.id,
                opened=progress["opened"],
                total=len(course.lessons),
                on_select=lambda c=course, grade=class_level: self._open_book(c, grade),
                fill_color=PASTELS[index % len(PASTELS)],
                class_label=(f"कक्षा {class_level}" if a.lang == "hi" else f"Class {class_level}"),
                offline_label="ऑफ़लाइन उपलब्ध" if a.lang == "hi" else "Available offline",
                progress_label="अध्याय खुले" if a.lang == "hi" else "chapters opened",
            ))
        col.add_widget(subjects)

    def _select_class(self, class_level):
        a = _app()
        self.selected_class = class_level
        a.current_books_class = class_level
        self.on_pre_enter()

    def _open_book(self, course, class_level):
        a = _app()
        a.current_books_class = class_level
        a.current_study_class = class_level
        a.current_subject = course.id
        a.current_study_lesson = None
        a.db.record_book_open(a.student_id, course.id, class_level)
        overlay = BookOpeningOverlay(
            course=course,
            class_level=class_level,
            lang=a.lang,
            on_complete=lambda: a.open_study_material(course.id, class_level=class_level),
            size_hint=(1, 1),
        )
        self.add_widget(overlay)
        overlay.open()


class ScienceScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return _app().tr("subject_science")

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(a.tr("labs_title"), "18sp"))
        for exp in experiments_for_class(student["class_level"]):
            card = LearningCard(orientation="vertical", padding=dp(12),
                                size_hint_y=None, height=dp(116))
            card.add_widget(_label(a.tr(exp.title_key), "18sp"))
            card.add_widget(_label(a.tr(exp.desc_key), "14sp"))
            card.bind(on_release=lambda _c, e=exp: a.open_experiment(e.id))
            col.add_widget(card)
        col.add_widget(_button(a.tr("start_quiz"), lambda: a.start_quiz("science")))


class VirtualObjectCard(ButtonBehavior, MDBoxLayout):
    def __init__(self, caption, kind, on_select, **kwargs):
        self.selected = False
        self.correct = None
        self.on_select = on_select
        super().__init__(orientation="vertical", spacing=dp(2), padding=dp(5),
                         size_hint_y=None, height=dp(158), **kwargs)
        self.bind(pos=self._draw_card, size=self._draw_card)
        self.add_widget(VirtualObjectIcon(
            kind, size_hint=(None, None), size=(dp(104), dp(104)),
            pos_hint={"center_x": 0.5}))
        self.add_widget(_label(caption, "13sp", halign="center"))
        self._draw_card()

    def on_release(self):
        self.on_select()

    def _draw_card(self, *_):
        if not hasattr(self, "canvas"):
            return
        self.canvas.before.clear()
        with self.canvas.before:
            if self.correct is True:
                Color(0.78, 0.94, 0.80, 1)
            elif self.correct is False:
                Color(1, 0.84, 0.80, 1)
            elif self.selected:
                Color(0.82, 0.93, 0.98, 1)
            else:
                Color(1, 1, 1, 0.96)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(dp(12), dp(12))])
            Color(0.12, 0.49, 0.55, 1) if self.selected else Color(
                0.72, 0.78, 0.80, 1)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(12)),
                 width=dp(2) if self.selected else dp(1))


class ActivityRenderer(MDBoxLayout):
    """Render validated activity configuration without per-lesson screen code."""

    def __init__(self, config, on_tutor=None, on_attempt=None, on_complete=None,
                 **kwargs):
        super().__init__(
            orientation="vertical", adaptive_height=True, spacing=dp(8),
            padding=dp(12), **kwargs)
        self.config = config
        self.on_attempt = on_attempt
        self.on_complete = on_complete
        self.lang = config.language
        self.selected_object_id = None
        self.object_cards = []
        template = ACTIVITY_TEMPLATES[config.activity_type]
        title = template.title_en if self.lang == "en" else template.title_hi
        self.add_widget(_label(title, "18sp", bold=True))
        self.add_widget(_label(config.objective, "14sp", bold=True))
        self.add_widget(_label(config.instructions, "16sp"))
        if config.materials:
            self.add_widget(_label(
                ("Materials: " if self.lang == "en" else "सामग्री: ")
                + ", ".join(config.materials),
                "13sp",
            ))
        self.add_widget(_label(config.safety_instructions, "13sp"))
        if config.interactive_objects:
            self.object_grid = ResponsiveGrid(
                compact_columns=2, wide_columns=3, spacing=dp(8))
            self.add_widget(self.object_grid)
            for item in config.interactive_objects:
                label = item.label_en if self.lang == "en" else item.label_hi
                card = VirtualObjectCard(
                    label, item.visual_id,
                    lambda object_id=item.object_id: self._choose(object_id),
                )
                self.object_cards.append((item.object_id, card))
                self.object_grid.add_widget(card)
        else:
            self.add_widget(_label(
                "Observe a safe example, then record that you completed the task."
                if self.lang == "en"
                else "सुरक्षित उदाहरण देखें और गतिविधि पूरी होने पर दर्ज करें।",
                "14sp",
            ))
        self.feedback = _label("", "14sp")
        self.add_widget(self.feedback)
        if on_tutor is not None:
            self.add_widget(_button(
                "Ask the tutor for practical help"
                if self.lang == "en" else "प्रयोग में मदद के लिए ट्यूटर से पूछें",
                on_tutor, "text"))
        self.add_widget(_button(
            "Check my choice" if self.lang == "en" and config.interactive_objects
            else "मेरी पसंद जाँचें" if config.interactive_objects
            else "I completed the observation" if self.lang == "en"
            else "मैंने अवलोकन पूरा किया",
            self._run,
            "filled",
        ))

    def _choose(self, object_id):
        self.selected_object_id = object_id
        for configured_id, card in self.object_cards:
            card.selected = configured_id == object_id
            card.correct = None
            card._draw_card()
        self.feedback.text = (
            "Choice selected. Check it when ready."
            if self.lang == "en" else "पसंद चुन ली गई। तैयार होने पर जाँचें।"
        )

    def _run(self):
        selected = (
            (self.selected_object_id,) if self.selected_object_id is not None else ()
        )
        result = validate_activity_response(
            self.config,
            selected_object_ids=selected,
            acknowledged=not self.config.interactive_objects,
        )
        if self.on_attempt is not None:
            self.on_attempt(self.config.chapter_id, result.is_correct)
        for object_id, card in self.object_cards:
            card.correct = None if result.is_correct is None else (
                object_id == self.selected_object_id and result.is_correct
            )
            card._draw_card()
        message = result.feedback
        if result.completed and result.expected_outcome:
            message += "\n" + (
                ("Expected outcome: " if self.lang == "en" else "अपेक्षित परिणाम: ")
                + result.expected_outcome
            )
        self.feedback.text = message
        if (result.completed and result.is_correct is not False
                and self.on_complete is not None):
            self.on_complete(
                self.config.chapter_id,
                result.is_correct,
            )


class LessonFlowWidget(MDBoxLayout):
    """Six-stage explain, predict, try, result, and assess lesson flow."""

    _stage_ids = (
        "explain", "predict", "demonstrate", "activity", "result", "assessment"
    )

    def __init__(
        self, experience, start_stage=0, on_evidence=None,
        on_assessment_complete=None, on_practical_attempt=None, **kwargs
    ):
        super().__init__(
            orientation="vertical", adaptive_height=True, spacing=dp(8),
            padding=dp(12), **kwargs)
        self.experience = experience
        self.on_evidence = on_evidence
        self.on_assessment_complete = on_assessment_complete
        self.on_practical_attempt = on_practical_attempt
        self.lang = experience.language
        self.stage_index = min(max(0, start_stage), len(self._stage_ids) - 1)
        self.answer_revealed = False
        self.finished = False
        self.assessment_passed = False
        self.assessment_input = ""
        self.assessment_feedback = ""
        self.stage_content = MDBoxLayout(
            orientation="vertical", adaptive_height=True, spacing=dp(8))
        self.add_widget(self.stage_content)
        self.navigation = MDBoxLayout(
            orientation="horizontal", adaptive_height=True, spacing=dp(8))
        self.add_widget(self.navigation)
        self._render()

    def _render(self):
        en = self.lang == "en"
        self.stage_content.clear_widgets()
        self.navigation.clear_widgets()
        if self.finished:
            self.stage_content.add_widget(_label(
                "Lesson complete!" if en else "पाठ पूरा हुआ!",
                "18sp", bold=True))
            self.navigation.add_widget(_button(
                "Review lesson" if en else "पाठ फिर देखें",
                self._review, "outlined"))
            return

        stage_id = self._stage_ids[self.stage_index]
        titles = {
            "explain": ("Understand the concept", "अवधारणा समझें"),
            "predict": ("Make a prediction", "अनुमान लगाएँ"),
            "demonstrate": ("See the demonstration", "प्रदर्शन देखें"),
            "activity": ("Try it yourself", "अब आप करके देखें"),
            "result": ("Explore the result", "परिणाम समझें"),
            "assessment": ("Quick knowledge check", "ज्ञान की छोटी जाँच"),
        }
        self.stage_content.add_widget(_label(
            f"{self.stage_index + 1} / {len(self._stage_ids)}  ·  "
            f"{titles[stage_id][1 if not en else 0]}",
            "18sp", bold=True))
        transformation = self.experience.transformation
        if stage_id == "explain":
            self.stage_content.add_widget(_label(
                transformation.simple_explanation or
                ("No explanation is available in this lesson."
                 if en else "इस पाठ में व्याख्या उपलब्ध नहीं है।")
            ))
            if self.experience.concept.learning_objectives:
                self.stage_content.add_widget(_label(
                    ("Learning objective: " if en else "सीखने का उद्देश्य: ")
                    + self.experience.concept.learning_objectives[0],
                    "14sp",
                ))
            if transformation.everyday_analogy:
                self.stage_content.add_widget(_label(
                    ("Everyday example: " if en else "रोज़मर्रा का उदाहरण: ")
                    + transformation.everyday_analogy,
                    "14sp",
                ))
        elif stage_id == "predict":
            self.stage_content.add_widget(_label(
                self.experience.prediction_prompt, "16sp"))
            self.stage_content.add_widget(_label(
                self.experience.activity.instructions, "14sp"))
        elif stage_id == "demonstrate":
            self.stage_content.add_widget(_label(
                transformation.step_by_step_demonstration or
                ("Review the explanation and activity instructions."
                 if en else "व्याख्या और गतिविधि के निर्देश फिर पढ़ें।")
            ))
        elif stage_id == "activity":
            self.stage_content.add_widget(ActivityRenderer(
                self.experience.activity,
                on_attempt=self.on_practical_attempt,
                on_complete=self._practice_completed,
            ))
        elif stage_id == "result":
            self.stage_content.add_widget(_label(
                self.experience.result_explanation, "16sp"))
        elif stage_id == "assessment":
            self.stage_content.add_widget(_label(
                transformation.knowledge_check or
                ("No assessment question is available for this lesson."
                 if en else "इस पाठ के लिए जाँच प्रश्न उपलब्ध नहीं है।"),
                "16sp",
            ))
            if transformation.knowledge_check and transformation.knowledge_answer:
                hint = (
                    "Type your answer without looking it up."
                    if en else "उत्तर देखे बिना अपना जवाब लिखें।"
                )
                self.assessment_field = MDTextField(
                    MDTextFieldHintText(text=hint),
                    mode="outlined",
                    multiline=False,
                    size_hint_y=None,
                    height=dp(56),
                )
                self.assessment_field.text = self.assessment_input
                self.stage_content.add_widget(self.assessment_field)
                self.stage_content.add_widget(_button(
                    "Check answer" if en else "जवाब जाँचें",
                    self._submit_assessment, "tonal"))
                if self.assessment_feedback:
                    self.stage_content.add_widget(_label(
                        self.assessment_feedback, "14sp", bold=True))
            if self.assessment_passed:
                self.stage_content.add_widget(_label(
                    "Assessment passed. You can finish this chapter."
                    if en else "जाँच सफल। अब आप अध्याय पूरा कर सकते हैं।",
                    "14sp", bold=True))

        if self.stage_index:
            self.navigation.add_widget(_button(
                "Previous" if en else "पिछला",
                self._previous, "outlined"))
        next_text = (
            ("Finish lesson" if en else "पाठ पूरा करें")
            if self.stage_index == len(self._stage_ids) - 1
            else ("Next" if en else "आगे")
        )
        self.next_button = _button(next_text, self._next, "filled")
        if (self.stage_index == len(self._stage_ids) - 1
                and not self.assessment_passed):
            self.next_button.disabled = True
        self.navigation.add_widget(self.next_button)

    def _previous(self):
        self.stage_index = max(0, self.stage_index - 1)
        self.answer_revealed = False
        self._render()

    def _next(self):
        if self.stage_index == len(self._stage_ids) - 1:
            if not self.assessment_passed:
                return
            if self.on_assessment_complete is not None:
                self.on_assessment_complete(self.experience.activity.chapter_id)
            self.finished = True
        else:
            self.stage_index += 1
            if self.stage_index == 3 and self.on_evidence is not None:
                self.on_evidence(
                    self.experience.activity.chapter_id,
                    "learn",
                    None,
                )
        self._render()

    def _review(self):
        self.finished = False
        self.stage_index = 0
        self._render()

    @staticmethod
    def _normalize_answer(value):
        import unicodedata

        normalized = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(
            "".join(char for char in normalized
                    if char.isalnum() or char.isspace()).split()
        )

    def _practice_completed(self, chapter_id, is_correct):
        if self.on_evidence is not None:
            self.on_evidence(chapter_id, "practice", is_correct)

    def _submit_assessment(self):
        self.assessment_input = self.assessment_field.text
        expected = self.experience.transformation.knowledge_answer
        submitted = self._normalize_answer(self.assessment_input)
        accepted = self._normalize_answer(expected)
        self.assessment_passed = bool(submitted and submitted == accepted)
        en = self.lang == "en"
        self.assessment_feedback = (
            "Well done! Your answer matches the lesson."
            if self.assessment_passed and en
            else "बहुत अच्छा! आपका उत्तर पाठ से मेल खाता है।"
            if self.assessment_passed
            else "Not quite. Review the lesson and try again."
            if en
            else "अभी सही नहीं। पाठ फिर पढ़ें और प्रयास करें।"
        )
        if self.assessment_passed and self.on_evidence is not None:
            self.on_evidence(
                self.experience.activity.chapter_id,
                "knowledge_check",
                True,
            )
        self._render()


class StudyMaterialScreen(BaseScreen):
    back_to = HOME

    def __init__(self, **kw):
        super().__init__(**kw)
        self.virtual_lab_open = False
        self.practical_labs_open: set[str] = set()
        self.lesson_flow_open = False
        self.lesson_flow_start_stage = 0

    def _course_catalog(self):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = a.current_study_class or student["class_level"]
        return a.db.study_courses(class_level)

    def _course(self):
        return self._course_catalog().get(_app().current_subject)

    def _title(self):
        course = self._course()
        if course is None:
            return _app().tr("study_material")
        return course.title_hi if _app().lang == "hi" else course.title_en

    def build_content(self, box):
        a = _app()
        course = self._course()
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        if course is None:
            col.add_widget(_label(a.tr("no_data")))
            return

        student = a.db.get_student(a.student_id)
        class_level = a.current_study_class or student["class_level"]
        book = course.book_hi if a.lang == "hi" else course.book_en
        title = course.title_hi if a.lang == "hi" else course.title_en
        progress = a.db.book_progress(a.student_id, course.id, class_level)
        col.add_widget(BookCoverArt(
            book,
            title,
            class_level,
            course.id,
            fill_color=PASTELS[sum(ord(ch) for ch in course.id) % len(PASTELS)],
            size_hint_y=None,
            height=dp(178),
            class_label=(f"कक्षा {class_level}" if a.lang == "hi" else f"Class {class_level}"),
        ))
        col.add_widget(ProgressCard(
            "पढ़ने की प्रगति" if a.lang == "hi" else "Reading progress",
            f"{progress['opened']} / {len(course.lessons)} " +
            ("अध्याय खुले" if a.lang == "hi" else "chapters opened"),
            "ऑफ़लाइन उपलब्ध" if a.lang == "hi" else "Available offline",
            fill_color=(0.91, 0.97, 0.91, 1),
            progress=progress["opened"] / len(course.lessons) * 100 if course.lessons else 0,
        ))
        col.add_widget(_label(
            (f"कक्षा {class_level}  ·  {book}  ·  "
             f"{len(course.lessons)} पाठ" if a.lang == "hi"
             else f"Class {class_level}  ·  "
             f"{book}  ·  {len(course.lessons)} lessons"), "14sp"))
        col.add_widget(_button(
            "आधिकारिक NCERT पुस्तक खोलें" if a.lang == "hi" else "Open official NCERT textbook",
            lambda: self._open_source(
                course.source_url_hi if a.lang == "hi" and course.source_url_hi
                else course.source_url), "text"))
        self.message = _label("", "14sp")
        col.add_widget(self.message)

        selected = next(
            (lesson for lesson in course.lessons
             if lesson.id == a.current_study_lesson),
            None,
        )
        if selected is None:
            statuses = a.db.lesson_statuses(a.student_id, course.id, class_level)
            bookmarks = a.db.bookmarked_lessons(a.student_id, course.id, class_level)
            for number, lesson in enumerate(course.lessons, 1):
                text = lesson.hi if a.lang == "hi" else lesson.en
                chapter = lesson.chapter_hi if a.lang == "hi" else lesson.chapter_en
                status = statuses.get(lesson.id)
                state = (
                    "बुकमार्क किया" if a.lang == "hi" and lesson.id in bookmarks
                    else "पूरा" if a.lang == "hi" and status == "completed"
                    else "जारी रखें" if a.lang == "hi" and status == "started"
                    else "Bookmarked" if lesson.id in bookmarks
                    else "Completed" if status == "completed"
                    else "Continue reading" if status == "started"
                    else "Available offline" if a.lang == "en"
                    else "ऑफ़लाइन उपलब्ध"
                )
                col.add_widget(ChapterCard(
                    f"{number}. {chapter}",
                    f"{text.focus}  ·  {state}",
                    lambda lid=lesson.id: self._open_lesson(lid),
                    completed=status == "completed",
                ))
            if course.id == "math":
                col.add_widget(_button(
                    "गणित प्रश्नोत्तरी खेलें" if a.lang == "hi" else "Try the Math quiz",
                    lambda: a.start_quiz("math"), "tonal"))
            return

        text = selected.hi if a.lang == "hi" else selected.en
        chapter = selected.chapter_hi if a.lang == "hi" else selected.chapter_en
        col.add_widget(_button(
            "विषयों पर वापस जाएँ" if a.lang == "hi" else "Back to topics",
            self._back_to_topics, "text"))
        col.add_widget(_label(chapter, "20sp", bold=True))
        col.add_widget(_label(text.focus, "16sp", bold=True))
        col.add_widget(_label("सीखें" if a.lang == "hi" else "Learn", "16sp", bold=True))
        col.add_widget(_label(text.learn))
        col.add_widget(_label("करके देखें" if a.lang == "hi" else "Try it", "16sp", bold=True))
        col.add_widget(_label(text.activity))
        lesson_source = a.db.lesson_source(
            class_level, course.id, selected.id, a.lang)
        if lesson_source is None:
            col.add_widget(_label(
                "Structured lesson content is unavailable."
                if a.lang == "en" else "पाठ की संरचित सामग्री उपलब्ध नहीं है।",
                "14sp",
            ))
        else:
            activity_source = a.db.virtual_activity(
                class_level, course.id, selected.id)
            activity, object_ids = activity_source or (None, ())
            experience = build_lesson_experience(
                lesson_source, activity, object_ids)
            quest = a.db.chapter_quest(
                a.student_id, class_level, course.id, selected.id, a.lang)
            task_labels = {
                "read": ("पाठ पढ़ें", "Read the chapter"),
                "learn": ("मुख्य विचार सीखें", "Learn key concepts"),
                "practice": ("गतिविधि करें", "Practice the activity"),
                "knowledge_check": ("ज्ञान-जाँच पास करें", "Pass the knowledge check"),
                "assessment": ("अध्याय मूल्यांकन पूरा करें", "Complete the chapter assessment"),
            }
            col.add_widget(ProgressCard(
                "अध्याय खोज" if a.lang == "hi" else "Chapter quest",
                f"{sum(task['completed'] for task in quest['tasks'])} / "
                f"{len(quest['tasks'])} "
                + ("कार्य पूरे" if a.lang == "hi" else "tasks complete"),
                "सभी चरण पूरे करके खोज समाप्त करें।" if a.lang == "hi"
                else "Complete each learning step to finish the quest.",
                progress=quest["progress"] * 100,
                fill_color=(0.96, 0.93, 1, 1),
            ))
            for task in quest["tasks"]:
                check = "✓" if task["completed"] else "○"
                col.add_widget(_label(
                    f"{check} {task_labels[task['key']][1 if a.lang == 'en' else 0]}",
                    "14sp",
                ))
            practical_labs = a.db.practical_labs_for_chapter(
                class_level, course.id, selected.id)
            for link in practical_labs:
                lab_config = bind_lab(
                    get_lab(link["activity_id"]),
                    link["chapter_id"],
                    link["concept_id"],
                )
                if lab_config.chapter_id is None or lab_config.concept_id is None:
                    raise ValueError("A linked practical lab needs a chapter concept.")
                progress = a.db.virtual_lab_progress(
                    a.student_id,
                    link["chapter_id"],
                    link["concept_id"],
                    link["activity_id"],
                )
                lab_title = (
                    lab_config.title_en if a.lang == "en"
                    else lab_config.title_hi
                )
                col.add_widget(_button(
                    (("Close lab · " if a.lang == "en" else "प्रयोगशाला बंद करें · ")
                     if link["activity_id"] in self.practical_labs_open else "")
                    + lab_title,
                    lambda activity_id=link["activity_id"]:
                        self._toggle_practical_lab(activity_id),
                    "tonal",
                ))
                if link["activity_id"] in self.practical_labs_open:
                    col.add_widget(VirtualPracticalLab(
                        lab_config,
                        language=a.lang,
                        progress=progress,
                        on_progress=lambda config, level, result:
                            self._record_practical_lab_progress(
                                config, level.level_id, result,
                            ),
                        on_complete=lambda config, level:
                            self._complete_practical_lab(
                                course.id, selected.id, class_level,
                            ),
                    ))
            if activity is not None:
                col.add_widget(_button(
                    ("प्रयोगशाला बंद करें" if self.virtual_lab_open else "आभासी करके देखें")
                    if a.lang == "hi"
                    else ("Close virtual lab" if self.virtual_lab_open else "Try it virtually"),
                    self._toggle_virtual_lab, "tonal"))
                if self.virtual_lab_open:
                        col.add_widget(ActivityRenderer(
                            experience.activity,
                            on_tutor=lambda: a.open_tutor(
                                course.id,
                                selected.id,
                                class_level,
                                mode="practical_guide",
                            ),
                            on_complete=lambda chapter_id, is_correct:
                                self._record_quest_evidence(
                                    course.id, selected.id, class_level,
                                    "practice", is_correct,
                                ),
                            on_attempt=lambda chapter_id, is_correct:
                                self._record_legacy_practical_attempt(
                                    course.id, selected.id, class_level,
                                    experience.activity.activity_id,
                                    is_correct,
                                ),
                        ))
            col.add_widget(_button(
                "सिद्धांत से प्रयोग तक सीखें" if a.lang == "hi"
                else "Start theory-to-practical lesson",
                self._toggle_lesson_flow,
                "filled",
            ))
            if self.lesson_flow_open:
                col.add_widget(LessonFlowWidget(
                    experience,
                    start_stage=self.lesson_flow_start_stage,
                    on_evidence=lambda chapter_id, evidence_type, correct:
                        self._record_quest_evidence(
                            course.id, selected.id, class_level,
                            evidence_type, correct,
                        ),
                    on_assessment_complete=lambda chapter_id:
                        self._complete_chapter_assessment(
                            course.id, selected.id, class_level,
                        ),
                    on_practical_attempt=lambda chapter_id, is_correct:
                        self._record_legacy_practical_attempt(
                            course.id, selected.id, class_level,
                            experience.activity.activity_id, is_correct,
                        ),
                ))
        col.add_widget(_label("जाँचें" if a.lang == "hi" else "Quick check", "16sp", bold=True))
        col.add_widget(_label(text.check))
        col.add_widget(_label(
            ("उत्तर: " if a.lang == "hi" else "Answer: ") + text.answer, "14sp"))
        completed = a.db.lesson_statuses(
            a.student_id, course.id, class_level).get(selected.id) == "completed"
        quest = a.db.chapter_quest(
            a.student_id, class_level, course.id, selected.id, a.lang)
        assessment_completed = next(
            task["completed"] for task in quest["tasks"]
            if task["key"] == "assessment"
        )
        assessment_button = _button(
            ("पाठ पूरा हुआ" if completed else "मूल्यांकन पास करके पूरा करें")
            if a.lang == "hi"
            else ("Chapter completed" if completed
                  else "Pass the assessment to complete this chapter"),
            self._complete_lesson,
            "tonal",
        )
        assessment_button.disabled = completed or not assessment_completed
        col.add_widget(assessment_button)
        col.add_widget(_button(
            "पृष्ठों में पढ़ें" if a.lang == "hi" else "Read this chapter",
            a.open_reader,
            "filled",
        ))
        col.add_widget(_button(
            "इस पाठ के बारे में ट्यूटर से पूछें" if a.lang == "hi"
            else "Ask the tutor about this lesson",
            lambda: a.open_tutor(course.id, selected.id, class_level), "tonal"))

    def _open_lesson(self, lesson_id):
        a = _app()
        class_level = a.current_study_class or a.db.get_student(a.student_id)["class_level"]
        a.db.record_lesson_open(
            a.student_id, a.current_subject, lesson_id, class_level)
        a.current_study_lesson = lesson_id
        self.virtual_lab_open = False
        self.lesson_flow_open = False
        self.lesson_flow_start_stage = 0
        self.on_pre_enter()

    def _complete_lesson(self):
        a = _app()
        if a.current_subject and a.current_study_lesson:
            class_level = a.current_study_class or a.db.get_student(a.student_id)["class_level"]
            quest = a.db.chapter_quest(
                a.student_id, class_level, a.current_subject,
                a.current_study_lesson, a.lang,
            )
            if any(task["key"] == "assessment" and task["completed"]
                   for task in quest["tasks"]):
                a.db.complete_lesson(
                    a.student_id, a.current_subject,
                    a.current_study_lesson, class_level)
                a.request_sync()
            self.on_pre_enter()

    def _record_quest_evidence(
        self, course_id, lesson_id, class_level, evidence_type, correct,
    ):
        a = _app()
        evidence = a.db.record_chapter_evidence(
            a.student_id,
            class_level,
            course_id,
            lesson_id,
            evidence_type,
            f"{evidence_type}:{class_level}:{course_id}:{lesson_id}",
            correct,
        )
        if evidence["reward"]["xp"] or evidence["new_badges"]:
            a.request_sync()

    def _record_practical_lab_progress(
        self, config, level_id, result,
    ):
        a = _app()
        if config.chapter_id is None or config.concept_id is None:
            raise ValueError("A practical lab must be bound to a chapter concept.")
        progress = a.db.record_virtual_lab_progress(
            a.student_id,
            config.chapter_id,
            config.concept_id,
            config.activity_id,
            level_id,
            result.correct,
            result.completed,
        )
        a.request_sync()
        return progress

    def _record_legacy_practical_attempt(
        self, course_id, lesson_id, class_level, activity_id, correct,
    ):
        a = _app()
        a.db.record_practical_attempt(
            a.student_id, class_level, course_id, lesson_id,
            activity_id, correct,
        )
        a.request_sync()

    def _complete_practical_lab(self, course_id, lesson_id, class_level):
        self._record_quest_evidence(
            course_id, lesson_id, class_level, "practice", True
        )

    def _complete_chapter_assessment(self, course_id, lesson_id, class_level):
        a = _app()
        self._record_quest_evidence(
            course_id, lesson_id, class_level, "assessment", True
        )
        a.db.complete_lesson(
            a.student_id, course_id, lesson_id, class_level
        )
        a.request_sync()

    def _back_to_topics(self):
        _app().current_study_lesson = None
        self.virtual_lab_open = False
        self.practical_labs_open.clear()
        self.lesson_flow_open = False
        self.on_pre_enter()

    def _toggle_practical_lab(self, activity_id: str):
        if activity_id in self.practical_labs_open:
            self.practical_labs_open.remove(activity_id)
        else:
            self.practical_labs_open.clear()
            self.practical_labs_open.add(activity_id)
        self.virtual_lab_open = False
        self.lesson_flow_open = False
        self.on_pre_enter()

    def _toggle_virtual_lab(self):
        self.virtual_lab_open = not self.virtual_lab_open
        if self.virtual_lab_open:
            self.lesson_flow_open = False
            self.practical_labs_open.clear()
        self.on_pre_enter()

    def _toggle_lesson_flow(self):
        self.lesson_flow_open = not self.lesson_flow_open
        if self.lesson_flow_open:
            self.virtual_lab_open = False
            self.practical_labs_open.clear()
            self.lesson_flow_start_stage = 0
        self.on_pre_enter()

    def _open_source(self, url):
        import webbrowser

        if not webbrowser.open(url):
            self.message.text = (
                "आधिकारिक पुस्तक का लिंक नहीं खुला।" if _app().lang == "hi"
                else "Could not open the official textbook link."
            )


class ReaderScreen(BaseScreen):
    back_to = STUDY

    def __init__(self, **kw):
        super().__init__(**kw)
        self.page_index = 0
        self.text_scale = 1.0
        self.answer_revealed = False
        self._swipe_start = {}

    def _title(self):
        return "पाठक" if _app().lang == "hi" else "Chapter reader"

    def _course_catalog(self):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = a.current_study_class or student["class_level"]
        return a.db.study_courses(class_level)

    def _current_course_lesson(self):
        a = _app()
        course = self._course_catalog().get(a.current_subject)
        lesson = next(
            (item for item in course.lessons if item.id == a.current_study_lesson),
            None,
        ) if course else None
        return course, lesson

    def build_content(self, box):
        a = _app()
        course, lesson = self._current_course_lesson()
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        if course is None or lesson is None:
            col.add_widget(_label(a.tr("no_data")))
            return

        class_level = a.current_study_class or a.db.get_student(a.student_id)["class_level"]
        title = lesson.chapter_hi if a.lang == "hi" else lesson.chapter_en
        book = course.book_hi if a.lang == "hi" else course.book_en
        state = a.db.reader_state(
            a.student_id, course.id, lesson.id, class_level)
        self.page_index = min(max(0, state["last_page"]), 3)
        self.bookmarked = state["bookmarked"]
        self.answer_revealed = False
        col.add_widget(_label(
            (f"कक्षा {class_level} · {book}" if a.lang == "hi"
             else f"Class {class_level} · {book}"),
            "14sp", color=(0.34, 0.42, 0.48, 1)))
        col.add_widget(_label(title, "22sp", bold=True))

        self.page_flip = FlipLayer(
            size_hint_y=None,
            height=dp(300),
            hinge="left",
        )
        self.page_surface = RoundedPanel(
            orientation="vertical",
            padding=dp(22),
            spacing=dp(12),
            fill_color=(1, 1, 1, 1),
            border_color=(0.88, 0.89, 0.84, 1),
        )
        self.page_flip.add_widget(self.page_surface)
        col.add_widget(self.page_flip)
        self.page_indicator = _label("", "14sp", halign="center",
                                      color=(0.34, 0.42, 0.48, 1))
        col.add_widget(self.page_indicator)

        nav = ResponsiveGrid(compact_columns=2, wide_columns=2, spacing=dp(8))
        self.previous_button = _button(
            "पिछला पृष्ठ" if a.lang == "hi" else "Previous page",
            lambda: self._flip_to(self.page_index - 1),
            "tonal",
        )
        self.next_button = _button(
            "अगला पृष्ठ" if a.lang == "hi" else "Next page",
            lambda: self._flip_to(self.page_index + 1),
            "filled",
        )
        nav.add_widget(self.previous_button)
        nav.add_widget(self.next_button)
        col.add_widget(nav)

        actions = ResponsiveGrid(compact_columns=2, wide_columns=4, spacing=dp(8))
        actions.add_widget(_button(
            "विषय सूची" if a.lang == "hi" else "Contents",
            self._open_contents,
            "text",
        ))
        actions.add_widget(_button(
            "बुकमार्क हटाएँ" if a.lang == "hi" and self.bookmarked
            else "बुकमार्क" if a.lang == "hi"
            else "Remove bookmark" if self.bookmarked
            else "Bookmark",
            self._toggle_bookmark,
            "tonal",
        ))
        actions.add_widget(_button(
            "A-" if a.lang == "en" else "अ-",
            lambda: self._change_text_size(-0.1),
            "outlined",
        ))
        actions.add_widget(_button(
            "A+" if a.lang == "en" else "अ+",
            lambda: self._change_text_size(0.1),
            "outlined",
        ))
        col.add_widget(actions)

        tools = ResponsiveGrid(compact_columns=1, wide_columns=3, spacing=dp(8))
        tools.add_widget(_button(
            "ज़ोर से पढ़ें" if a.lang == "hi" else "Read aloud",
            self._read_aloud,
            "tonal",
        ))
        tools.add_widget(_button(
            "ट्यूटर से पूछें" if a.lang == "hi" else "Ask the tutor",
            lambda: a.open_tutor(
                course.id,
                lesson.id,
                class_level,
                section_type=("introduction", "theory", "activity", "quiz")[
                    self.page_index
                ],
            ),
            "tonal",
        ))
        tools.add_widget(_button(
            "प्रयोग करके देखें" if a.lang == "hi" else "Try it practically",
            self._try_practically,
            "filled",
        ))
        col.add_widget(tools)
        self._render_page()

    def _pages(self):
        a = _app()
        course, lesson = self._current_course_lesson()
        if lesson is None:
            return []
        text = lesson.hi if a.lang == "hi" else lesson.en
        if a.lang == "hi":
            return [
                ("इस अध्याय से मिलें", text.focus),
                ("सीखें", text.learn),
                ("करके देखें", text.activity),
                ("जाँचें", text.check),
            ]
        return [
            ("Meet this chapter", text.focus),
            ("Learn", text.learn),
            ("Try it", text.activity),
            ("Quick check", text.check),
        ]

    def _render_page(self):
        a = _app()
        course, lesson = self._current_course_lesson()
        if course is None or lesson is None or not hasattr(self, "page_surface"):
            return
        pages = self._pages()
        self.page_index = min(max(0, self.page_index), len(pages) - 1)
        heading, body = pages[self.page_index]
        self.page_surface.clear_widgets()
        self.page_surface.add_widget(_label(
            heading, 16, bold=True, color=(0.16, 0.39, 0.55, 1)))
        self.page_surface.add_widget(_label(
            body, f"{18 * self.text_scale}sp"))
        if self.page_index == 3 and self.answer_revealed:
            text = lesson.hi if a.lang == "hi" else lesson.en
            self.page_surface.add_widget(_label(
                ("उत्तर: " if a.lang == "hi" else "Answer: ") + text.answer,
                f"{16 * self.text_scale}sp",
                bold=True,
                color=(0.17, 0.52, 0.36, 1),
            ))
        if self.page_index == 3:
            self.page_surface.add_widget(_button(
                ("उत्तर छिपाएँ" if self.answer_revealed else "उत्तर देखें")
                if a.lang == "hi"
                else ("Hide answer" if self.answer_revealed else "Show answer"),
                self._toggle_answer,
                "text",
            ))
        self.page_indicator.text = (
            f"{self.page_index + 1} / {len(pages)}  ·  "
            + ("पृष्ठ" if a.lang == "hi" else "page")
        )
        self.previous_button.disabled = self.page_index == 0
        self.next_button.disabled = self.page_index == len(pages) - 1

    def _flip_to(self, target):
        if target < 0 or target >= 4:
            return
        old_page = self.page_index
        self._save_page()
        self.answer_revealed = False

        def update_page():
            self.page_index = target
            self._render_page()
            self._save_page()

        if _app().reduced_motion:
            update_page()
            return
        self.page_flip.hinge = "left" if target > old_page else "right"
        self.page_flip.flip(update_page)

    def _save_page(self):
        a = _app()
        if a.student_id is None or a.current_subject is None or a.current_study_lesson is None:
            return
        class_level = a.current_study_class or a.db.get_student(a.student_id)["class_level"]
        a.db.save_reader_state(
            a.student_id,
            a.current_subject,
            a.current_study_lesson,
            class_level,
            self.page_index,
            getattr(self, "bookmarked", None),
        )
        if self.page_index >= 1:
            study = a.root.get_screen(STUDY)
            study._record_quest_evidence(
                a.current_subject,
                a.current_study_lesson,
                class_level,
                "learn",
                None,
            )
        if self.page_index >= 3:
            study = a.root.get_screen(STUDY)
            study._record_quest_evidence(
                a.current_subject,
                a.current_study_lesson,
                class_level,
                "read",
                None,
            )

    def _toggle_answer(self):
        self.answer_revealed = not self.answer_revealed
        self._render_page()

    def _change_text_size(self, amount):
        self.text_scale = max(0.8, min(1.5, self.text_scale + amount))
        self._render_page()

    def _toggle_bookmark(self):
        self.bookmarked = not self.bookmarked
        self._save_page()
        self.on_pre_enter()

    def _read_aloud(self):
        pages = self._pages()
        if pages:
            speak(pages[self.page_index][1])

    def _open_contents(self):
        a = _app()
        self._save_page()
        a.current_study_lesson = None
        a.go(STUDY, "right")

    def _try_practically(self):
        a = _app()
        self._save_page()
        study = a.root.get_screen(STUDY)
        study.virtual_lab_open = False
        study.lesson_flow_open = True
        study.lesson_flow_start_stage = 3
        a.go(STUDY, "right")

    def on_touch_down(self, touch):
        if hasattr(self, "page_flip") and self.page_flip.collide_point(*touch.pos):
            self._swipe_start[touch.uid] = touch.pos
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        start = self._swipe_start.pop(touch.uid, None)
        if start is not None:
            dx = touch.x - start[0]
            dy = touch.y - start[1]
            if abs(dx) > dp(48) and abs(dx) > abs(dy):
                self._flip_to(self.page_index + (1 if dx < 0 else -1))
        return super().on_touch_up(touch)

    def on_leave(self, *_):
        if hasattr(self, "page_flip"):
            self._save_page()
        super().on_leave()


class TutorScreen(BaseScreen):
    back_to = HOME

    def __init__(self, **kw):
        super().__init__(**kw)
        self.active_mode = None
        self.question_text = ""
        self.speech_rate = 1.0

    def _title(self):
        return "एनसीईआरटी ट्यूटर" if _app().lang == "hi" else "NCERT tutor"

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = a.current_tutor_class or student["class_level"]
        courses = a.db.study_courses(class_level)
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(
            "यह ट्यूटर चुने हुए पाठ-मार्गदर्शिका से उत्तर देता है और ऑफ़लाइन काम करता है।"
            if a.lang == "hi"
            else "This tutor works offline and answers from the selected lesson guide.",
            "14sp"))

        selected_course = a.current_tutor_course
        if selected_course not in courses:
            selected_course = None
            a.current_tutor_course = None
            a.current_tutor_lesson = None
            a.current_tutor_section = None
        subject_buttons = ResponsiveGrid(compact_columns=1, wide_columns=3, spacing=dp(8))
        subject_buttons.add_widget(_button(
            "सभी विषय" if a.lang == "hi" else "All subjects",
            lambda: self._select_course(None),
            "filled" if selected_course is None else "outlined"))
        for course in courses.values():
            title = course.title_hi if a.lang == "hi" else course.title_en
            subject_buttons.add_widget(_button(
                title, lambda cid=course.id: self._select_course(cid),
                "filled" if selected_course == course.id else "outlined"))
        col.add_widget(subject_buttons)

        selected_course_model = courses.get(selected_course)
        selected_lesson_id = a.current_tutor_lesson
        if selected_course_model is not None:
            chapter_grid = ResponsiveGrid(
                compact_columns=1, wide_columns=2, spacing=dp(6))
            for lesson in selected_course_model.lessons:
                chapter_title = (
                    lesson.chapter_hi if a.lang == "hi" else lesson.chapter_en
                )
                chapter_grid.add_widget(_button(
                    chapter_title,
                    lambda lid=lesson.id: self._select_lesson(lid),
                    "filled" if lesson.id == selected_lesson_id else "outlined",
                ))
            col.add_widget(_label(
                "अध्याय चुनें" if a.lang == "hi" else "Choose a chapter",
                "15sp", bold=True))
            col.add_widget(chapter_grid)
            if selected_lesson_id and not any(
                lesson.id == selected_lesson_id
                for lesson in selected_course_model.lessons
            ):
                selected_lesson_id = None
                a.current_tutor_lesson = None
                a.current_tutor_section = None

        source = None
        experience = None
        context = None
        if selected_course_model is not None and selected_lesson_id is not None:
            source = a.db.lesson_source(
                class_level, selected_course, selected_lesson_id, a.lang)
            if source is not None:
                activity_source = a.db.virtual_activity(
                    class_level, selected_course, selected_lesson_id)
                activity, object_ids = activity_source or (None, ())
                experience = build_lesson_experience(
                    source, activity, object_ids)
                context = tutor.build_chapter_context(
                    class_level,
                    courses,
                    selected_course,
                    selected_lesson_id,
                    source,
                    section_type=a.current_tutor_section,
                    activity=experience.activity,
                )
                col.add_widget(_label(
                    (f"कक्षा {class_level} · {selected_course_model.book_hi} · "
                     f"{source.title}" if a.lang == "hi"
                     else f"Class {class_level} · {selected_course_model.book_en} · "
                     f"{source.title}"),
                    "15sp", bold=True))
                if source.learning_objectives:
                    col.add_widget(_label(
                        ("सीखने का उद्देश्य: " if a.lang == "hi"
                         else "Learning objective: ")
                        + source.learning_objectives[0],
                        "14sp",
                    ))
                sections = ResponsiveGrid(
                    compact_columns=2, wide_columns=4, spacing=dp(6))
                for section in source.sections:
                    if section.section_type == "assessment":
                        continue
                    sections.add_widget(_button(
                        section.title,
                        lambda kind=section.section_type: self._select_section(kind),
                        "filled" if section.section_type == a.current_tutor_section
                        else "outlined",
                    ))
                col.add_widget(_label(
                    "वर्तमान भाग" if a.lang == "hi" else "Lesson sections",
                    "14sp", bold=True))
                col.add_widget(sections)

        modes = (
            ("explain", "समझाएँ", "Explain"),
            ("teach_me", "मुझे सिखाएँ", "Teach me"),
            ("word_meaning", "शब्द का अर्थ", "Word meaning"),
            ("ask_anything", "कुछ भी पूछें", "Ask anything"),
            ("practical_guide", "प्रयोग में मदद", "Practical guide"),
            ("revision", "दोहराव", "Revision"),
        )
        if self.active_mode not in tutor.TUTOR_MODES:
            self.active_mode = a.current_tutor_mode
        if self.active_mode not in tutor.TUTOR_MODES:
            self.active_mode = "teach_me" if context else "ask_anything"
        mode_grid = ResponsiveGrid(
            compact_columns=2, wide_columns=3, spacing=dp(7))
        for mode_id, title_hi, title_en in modes:
            mode_grid.add_widget(_button(
                title_hi if a.lang == "hi" else title_en,
                lambda mode=mode_id: self._select_mode(mode),
                "filled" if mode_id == self.active_mode else "outlined",
            ))
        col.add_widget(mode_grid)

        font_name = font_for_fields()
        field_kwargs = {"font_name": font_name} if font_name else {}
        if self.active_mode == "word_meaning":
            hint = "इस पाठ का शब्द लिखें" if a.lang == "hi" else "Type a word from this lesson"
        else:
            hint = "पाठ के बारे में प्रश्न लिखें" if a.lang == "hi" else "Ask about this lesson"
        self.question_field = MDTextField(
            MDTextFieldHintText(text=hint, **field_kwargs),
            mode="outlined", multiline=True, size_hint_y=None, height=dp(96), **field_kwargs)
        if self.active_mode in {"ask_anything", "word_meaning"}:
            self.question_field.text = self.question_text
            col.add_widget(self.question_field)
            col.add_widget(_button(
                "उत्तर खोजें" if a.lang == "hi" else "Find an answer",
                self._answer, "filled"))
        self.result_box = MDBoxLayout(
            orientation="vertical", spacing=dp(8), adaptive_height=True)
        col.add_widget(self.result_box)

        if self.active_mode in {"ask_anything", "word_meaning"}:
            if self.question_text:
                self._render_response(
                    tutor.respond_in_mode(
                        self.active_mode,
                        self.question_text,
                        courses,
                        lang=a.lang,
                        context=context,
                    ),
                    experience,
                )
        else:
            self._render_response(
                tutor.respond_in_mode(
                    self.active_mode, "", courses, lang=a.lang, context=context
                ),
                experience,
            )

    def _select_course(self, course_id):
        a = _app()
        a.current_tutor_course = course_id
        a.current_tutor_lesson = None
        a.current_tutor_section = None
        self.question_text = ""
        self.on_pre_enter()

    def _select_lesson(self, lesson_id):
        a = _app()
        a.current_tutor_lesson = lesson_id
        a.current_tutor_section = None
        self.question_text = ""
        self.on_pre_enter()

    def _select_section(self, section_type):
        a = _app()
        a.current_tutor_section = section_type
        self.on_pre_enter()

    def _select_mode(self, mode):
        a = _app()
        self.active_mode = mode
        a.current_tutor_mode = mode
        self.question_text = ""
        self.on_pre_enter()

    def _answer(self):
        a = _app()
        self.question_text = self.question_field.text.strip()
        if not self.question_text or len(self.question_text) > 1000:
            self.result_box.clear_widgets()
            self.result_box.add_widget(_label(
                "कृपया 1 से 1000 अक्षरों का प्रश्न लिखें।" if a.lang == "hi"
                else "Enter between 1 and 1,000 characters.", "14sp"))
            return
        a.current_tutor_mode = self.active_mode
        self.on_pre_enter()

    def _record_practical_attempt(self, activity_id, correct):
        a = _app()
        if (a.student_id is None or a.current_tutor_class is None
                or a.current_tutor_course is None
                or a.current_tutor_lesson is None):
            raise RuntimeError("The tutor practical activity has no chapter context.")
        a.db.record_practical_attempt(
            a.student_id,
            a.current_tutor_class,
            a.current_tutor_course,
            a.current_tutor_lesson,
            activity_id,
            correct,
        )
        a.request_sync()

    def _render_response(self, response, experience):
        a = _app()
        self.result_box.clear_widgets()
        english = a.lang == "en"
        self.voice_text = ""
        if response["kind"] in {"unavailable", "refusal"}:
            self.result_box.add_widget(_label(response["text"], "15sp"))
        elif response["kind"] == "lesson_explanation":
            self.result_box.add_widget(_label(response["text"], "16sp"))
            if response["objective"]:
                self.result_box.add_widget(_label(
                    ("Learning objective: " if english else "सीखने का उद्देश्य: ")
                    + response["objective"], "14sp"))
            self.voice_text = response["text"]
        elif response["kind"] == "guided_lesson":
            labels = (
                ("Simple explanation", response["explanation"]),
                ("Everyday example", response["example"]),
                ("Demonstration", response["demonstration"]),
                ("Try this question", response["question"]),
                ("", response["encouragement"]),
            ) if english else (
                ("सरल व्याख्या", response["explanation"]),
                ("रोज़मर्रा का उदाहरण", response["example"]),
                ("प्रदर्शन", response["demonstration"]),
                ("इस प्रश्न पर सोचें", response["question"]),
                ("", response["encouragement"]),
            )
            for title, text in labels:
                if text:
                    if title:
                        self.result_box.add_widget(_label(title, "14sp", bold=True))
                    self.result_box.add_widget(_label(text, "15sp"))
            self.voice_text = " ".join(
                (response["explanation"], response["example"],
                 response["demonstration"], response["question"])
            )
        elif response["kind"] in {"word_meaning", "word_context"}:
            self.result_box.add_widget(_label(
                response["word"] + ": " + response["meaning"], "15sp"))
            if response["example"]:
                self.result_box.add_widget(_label(
                    ("Lesson example: " if english else "पाठ का उदाहरण: ")
                    + response["example"], "14sp"))
            self.voice_text = " ".join(
                (response["word"], response["meaning"], response["example"])
            )
        elif response["kind"] in {"practical_guide", "observation_guide"}:
            self.result_box.add_widget(_label(
                "Try these steps:" if english else "इन चरणों को आज़माएँ:",
                "15sp", bold=True))
            for index, step in enumerate(response["steps"], 1):
                self.result_box.add_widget(_label(f"{index}. {step}", "15sp"))
            if response["materials"]:
                self.result_box.add_widget(_label(
                    ("Materials: " if english else "सामग्री: ")
                    + ", ".join(response["materials"]), "14sp"))
            self.result_box.add_widget(_label(
                ("Safety: " if english else "सुरक्षा: ")
                + response["safety"], "14sp"))
            if experience is not None and experience.activity.interactive_objects:
                self.result_box.add_widget(ActivityRenderer(
                    experience.activity,
                    on_attempt=lambda chapter_id, correct:
                        self._record_practical_attempt(
                            experience.activity.activity_id, correct,
                        ),
                ))
            self.voice_text = " ".join(response["steps"])
        elif response["kind"] == "revision_questions":
            self.result_box.add_widget(_label(
                "Try these questions. The tutor will not show the answers."
                if english else "इन प्रश्नों के उत्तर सोचें। ट्यूटर उत्तर नहीं दिखाएगा।",
                "14sp"))
            for index, question in enumerate(response["questions"], 1):
                self.result_box.add_widget(_label(f"{index}. {question}", "15sp"))
            self.result_box.add_widget(_label(
                response["encouragement"], "14sp"))
            self.voice_text = " ".join(response["questions"])
        elif response["kind"] == "answer":
            self.result_box.add_widget(_label(response["text"], "15sp"))
            self.voice_text = response["text"]
        for source_url in response.get("sources", ()):
            if source_url:
                self.result_box.add_widget(_button(
                    "आधिकारिक एनसीईआरटी पुस्तक खोलें" if not english
                    else "Open the official NCERT book",
                    lambda url=source_url: self._open_source(url), "text"))
        if self.voice_text:
            self._add_voice_controls()

    def _add_voice_controls(self):
        a = _app()
        english = a.lang == "en"
        controls = ResponsiveGrid(
            compact_columns=2, wide_columns=4, spacing=dp(6))
        controls.add_widget(_button(
            "चलाएँ" if not english else "Play",
            self._play_voice, "filled"))
        controls.add_widget(_button(
            "रोकें" if not english else "Pause",
            self._pause_voice, "outlined"))
        controls.add_widget(_button(
            "दोहराएँ" if not english else "Repeat",
            self._repeat_voice, "tonal"))
        controls.add_widget(_button(
            ("धीमा" if not english else "Slower") + "  "
            + f"{self.speech_rate:.2f}×",
            lambda: self._change_speech_rate(-0.1), "outlined"))
        controls.add_widget(_button(
            "तेज़" if not english else "Faster",
            lambda: self._change_speech_rate(0.1), "outlined"))
        self.result_box.add_widget(controls)
        self.voice_status = _label("", "13sp")
        self.result_box.add_widget(self.voice_status)

    def _play_voice(self):
        a = _app()
        if speech_controller().paused:
            succeeded = resume_speaking()
        else:
            succeeded = speak(self.voice_text, a.lang, self.speech_rate)
        self.voice_status.text = (
            "Playing." if succeeded and a.lang == "en"
            else "चल रहा है।" if succeeded
            else speech_controller().last_error
        )

    def _pause_voice(self):
        a = _app()
        succeeded = pause_speaking()
        self.voice_status.text = (
            "Paused. Resume starts this text again."
            if succeeded and a.lang == "en"
            else "रोक दिया। फिर चलाने पर पाठ शुरू से पढ़ा जाएगा।"
            if succeeded else speech_controller().last_error
        )

    def _repeat_voice(self):
        a = _app()
        succeeded = speak(self.voice_text, a.lang, self.speech_rate)
        self.voice_status.text = (
            "Repeating." if succeeded and a.lang == "en"
            else "दोहराया जा रहा है।" if succeeded
            else speech_controller().last_error
        )

    def _change_speech_rate(self, amount):
        self.speech_rate = min(1.25, max(0.75, self.speech_rate + amount))
        self.on_pre_enter()

    def _open_source(self, url):
        import webbrowser

        if not webbrowser.open(url):
            self.result_box.add_widget(_label(
                "आधिकारिक पुस्तक का लिंक नहीं खुला।" if _app().lang == "hi"
                else "Could not open the official textbook link.", "14sp"))


class QuizScreen(BaseScreen):
    back_to = HOME

    def __init__(self, **kw):
        super().__init__(**kw)
        self._session: QuizSession | None = None
        self.feedback: AnswerResult | None = None
        self.earned_badges: list[str] = []

    def _title(self):
        a = _app()
        session = a.quiz_session
        if session and session.subject_id in SUBJECTS:
            return a.tr(SUBJECTS[session.subject_id].name_key)
        return a.tr("start_quiz")

    def build_content(self, box):
        a = _app()
        session = a.quiz_session
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        if session is None:
            col.add_widget(_label(a.tr("no_data")))
            return
        if session is not self._session:
            self._session = session
            self.feedback = None
            self.earned_badges = []
        col.add_widget(_label(a.tr("lives_label", n=session.lives) + "   " +
                              a.tr("streak_label", n=session.streak) + "   " +
                              a.tr("plus_xp", n=session.xp), "14sp"))
        bar = MDLinearProgressIndicator(size_hint_y=None, height=dp(8))
        bar.value = session.progress * 100
        col.add_widget(bar)
        if self.feedback is not None and self.feedback.question is not None:
            result = self.feedback
            if result.correct:
                col.add_widget(_label(a.tr("correct"), "18sp"))
                detail = tutor.explanation(session.skill_id, a.lang)
            else:
                answer = a.tr(result.question.option_keys[result.question.correct])
                col.add_widget(_label(a.tr("wrong_short", answer=answer), "18sp"))
                detail = tutor.local_hint(session.skill_id, a.lang)
            col.add_widget(_label(detail, "16sp"))
            rewards = []
            if result.xp_gain:
                rewards.append(a.tr("plus_xp", n=result.xp_gain))
            if result.coins_gain:
                rewards.append(a.tr("coins_label", n=result.coins_gain))
            if rewards:
                col.add_widget(_label("  ·  ".join(rewards), "14sp"))
            col.add_widget(_button(a.tr("continue_quiz"), self._continue))
            return
        if session.finished or session.current is None:
            col.add_widget(_label(a.tr("quiz_over"), "22sp"))
            col.add_widget(_label(a.tr("quiz_score", score=session.percent, xp=session.xp)))
            if self.earned_badges:
                col.add_widget(_label(
                    "नई उपलब्धि!" if a.lang == "hi" else "New achievement unlocked!",
                    "17sp", bold=True))
                for badge_id in self.earned_badges:
                    col.add_widget(AchievementBadge(
                        a.tr(f"badge_{badge_id}"), unlocked=True, animate=True))
            col.add_widget(_button(a.tr("play_again"), lambda: a.start_quiz(session.subject_id)))
            col.add_widget(_button(a.tr("back"), lambda: a.go(HOME, "right"), "text"))
            return
        q = session.current
        col.add_widget(_label(a.tr("question_n", n=session.index + 1, total=session.total), "14sp"))
        question_panel = MDBoxLayout(orientation="vertical", padding=dp(12), adaptive_height=True)
        question_panel.add_widget(_label(a.tr(q.text_key), "22sp", bold=True))
        col.add_widget(question_panel)
        for i, key in enumerate(q.option_keys):
            col.add_widget(_button(a.tr(key), lambda i=i: self._answer(i)))

    def _answer(self, idx):
        a = _app()
        session = a.quiz_session
        q = session.current
        result = session.answer(idx)
        a.db.record_attempt(a.student_id, f"quiz_{session.subject_id}", session.skill_id, q.id,
                            result.correct, False)
        rewards = a.db.apply_session_rewards(a.student_id, session)
        self.earned_badges.extend(rewards["new_badges"])
        self.feedback = result
        speak(a.tr("correct") if result.correct else a.tr("not_quite"))
        a.request_sync()
        self.on_pre_enter()

    def _continue(self):
        self.feedback = None
        self.on_pre_enter()


class LabScreen(BaseScreen):
    back_to = SCIENCE

    def on_pre_enter(self, *_):
        self.view = None
        self.ran = False
        super().on_pre_enter()

    def on_leave(self, *_):
        if getattr(self, "view", None):
            self.view.stop_loop()
        super().on_leave()

    def _title(self):
        a = _app()
        if a.current_experiment:
            return a.tr(EXPERIMENTS[a.current_experiment].title_key)
        return a.tr("app_title")

    def build_content(self, box):
        a = _app()
        self.exp = EXPERIMENTS[a.current_experiment]
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(a.tr("lab_do"), "16sp"))
        self.view = LabView(MODELS[self.exp.lab](), on_finished=self._on_finished,
                            size_hint_y=None, height=dp(260))
        col.add_widget(self.view)
        self.result_label = _label("")
        col.add_widget(self.result_label)
        self.controls = ResponsiveGrid(compact_columns=1, wide_columns=3, spacing=dp(8),
                                       padding=dp(8))
        self._build_controls()
        col.add_widget(self.controls)
        col.add_widget(_button(a.tr("answer_question"), self._ask))
        self.view.start_loop()

    def _slider(self, label_key, key, lo, hi, value, step):
        a = _app()
        wrap = MDBoxLayout(orientation="vertical", adaptive_height=True, size_hint_x=1)
        wrap.add_widget(_label(a.tr(label_key), "14sp"))
        s = Slider(min=lo, max=hi, value=value, step=step, size_hint_y=None, height=dp(40))
        s.bind(value=lambda _w, v: self._param(key, v))
        wrap.add_widget(s)
        self.controls.add_widget(wrap)

    def _build_controls(self):
        a, lab = _app(), self.exp.lab
        if lab == "gravity":
            self._slider("height", "height", 50, 300, 300, 10)
        elif lab == "bounce":
            self._slider("bounciness", "elasticity", 0.0, 1.0, 0.7, 0.05)
        elif lab == "friction":
            for key in ("ice", "wood", "rough"):
                self.controls.add_widget(_button(a.tr(f"surf_{key}"),
                                                 lambda k=key: self._param("surface", k), "tonal"))
        go_key = "release" if lab == "friction" else "drop"
        self.controls.add_widget(_button(a.tr(go_key), self._go))
        self.controls.add_widget(_button(a.tr("reset"), self._reset, "text"))

    def _param(self, key, value):
        self.view.model.set_param(key, value)
        self.view.redraw()

    def _go(self):
        if self.view.model.finished:
            self.view.reset()
        self.view.model.start()

    def _reset(self):
        self.view.reset()
        self.result_label.text = ""

    def _on_finished(self, res):
        a, lab = _app(), self.exp.lab
        self.ran = True
        if lab == "gravity":
            self.result_label.text = a.tr("result_gravity", a=res["heavy"] or 0.0, b=res["light"] or 0.0)
        elif lab == "friction":
            self.result_label.text = a.tr("result_friction", d=res["distance"])
        else:
            self.result_label.text = a.tr("result_bounce", h=res["bounce_height"])

    def _ask(self):
        a = _app()
        if not self.ran:
            self.result_label.text = a.tr("run_first")
            return
        _, attempts = a.db.get_mastery(a.student_id, self.exp.skill_id)
        q = pick_question(self.exp, attempts)
        self._quiz_q = q
        self.result_label.text = a.tr(q.text_key)
        self.controls.clear_widgets()
        for i, key in enumerate(q.option_keys):
            self.controls.add_widget(_button(a.tr(key), lambda i=i: self._answer(i)))

    def _answer(self, idx):
        a = _app()
        q = self._quiz_q
        correct = idx == q.correct
        out = a.db.record_attempt(a.student_id, self.exp.id, self.exp.skill_id, q.id, correct, False)
        lines = [a.tr("correct") if correct else a.tr("not_quite")]
        lines.append(tutor.explanation(self.exp.skill_id, a.lang) if correct
                     else f"{a.tr('hint')}: {tutor.local_hint(self.exp.skill_id, a.lang)}")
        lines.append(a.tr("mastery_now", pct=round(out["p_after"] * 100)))
        self.result_label.text = "\n".join(lines)
        speak(lines[0])
        a.request_sync()
        self.controls.clear_widgets()
        self._build_controls()


class ProgressScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return _app().tr("my_progress")

    def build_content(self, box):
        a = _app()
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        stats = a.db.get_stats(a.student_id)
        col.add_widget(_label(a.tr("xp_label", xp=stats["xp"], level=level_for_xp(stats["xp"])), "18sp"))
        report = a.db.student_analytics(a.student_id, a.lang)
        col.add_widget(ProgressCard(
            "आज का सीखने का लक्ष्य" if a.lang == "hi" else "Today's learning goal",
            f"{report['today_time_seconds'] // 60} / {report['daily_goal_minutes']} "
            + ("मिनट" if a.lang == "hi" else "minutes"),
            f"{report['chapters_completed']} / {report['chapter_count']} "
            + ("अध्याय पूरे" if a.lang == "hi" else "chapters completed"),
            progress=report["daily_goal_percentage"],
            fill_color=(0.89, 0.96, 1, 1),
        ))
        col.add_widget(_label(
            f"{report['concepts_learned']} "
            + ("अवधारणाएँ सीखी" if a.lang == "hi" else "concepts learned")
            + f"  ·  {report['practical_activities_completed']} "
            + ("प्रयोग पूरे" if a.lang == "hi" else "practicals completed")
            + f"  ·  {report['learning_streak']} "
            + ("दिन की लय" if a.lang == "hi" else "day streak"),
            "15sp",
        ))
        mastery = a.db.all_mastery(a.student_id)
        if not any(n for _, n in mastery.values()):
            col.add_widget(_label(a.tr("no_data")))
        for sid, (p, n) in mastery.items():
            if n == 0:
                continue
            col.add_widget(_label(f"{a.tr(SKILLS[sid].name_key)}  —  {round(p * 100)}%  ({a.tr('attempts', n=n)})"))
            bar = MDLinearProgressIndicator(size_hint_y=None, height=dp(8))
            bar.value = p * 100
            col.add_widget(bar)


class LearningMapScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return "सीखने का सफ़र" if _app().lang == "hi" else "Learning journey"

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = student["class_level"]
        journey = a.db.learning_journey(
            a.student_id, class_level, a.lang)
        challenge = a.db.daily_challenge(a.student_id)
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        completed = sum(item["state"] == "completed" for item in journey)
        col.add_widget(ProgressCard(
            "सीखने का नक्शा" if a.lang == "hi" else "Learning map",
            f"{completed} / {len(journey)} "
            + ("अध्याय पूरे" if a.lang == "hi" else "chapters complete"),
            "हर अध्याय के चरण पूरे करके आगे बढ़ें।" if a.lang == "hi"
            else "Complete each chapter's learning steps to move forward.",
            progress=completed / len(journey) * 100 if journey else 0,
            fill_color=(0.89, 0.96, 1, 1),
        ))
        col.add_widget(_label(
            "आज की चुनौती" if a.lang == "hi" else "Today's challenge",
            "19sp", bold=True))
        daily = ProgressCard(
            challenge["chapter_title"],
            challenge["objective"],
            ("पूरा हुआ" if a.lang == "hi" and challenge["completed"]
             else "पूरा करें" if a.lang == "hi"
             else "Completed" if challenge["completed"] else "Complete this task"),
            fill_color=(1, 0.95, 0.83, 1),
            progress=100 if challenge["completed"] else 0,
        )
        col.add_widget(daily)
        course = a.db.study_courses(class_level).get(challenge["course_id"])
        if course is not None:
            col.add_widget(_button(
                "चुनौती खोलें" if a.lang == "hi" else "Open daily challenge",
                lambda: a.open_study_material(
                    course.id, challenge["lesson_id"], class_level),
                "filled",
            ))
        col.add_widget(_label(
            "वैकल्पिक दोहराव चुनौती" if a.lang == "hi"
            else "Optional revision challenge",
            "18sp", bold=True))
        col.add_widget(_button(
            "आज का पाठ दोहराएँ" if a.lang == "hi"
            else "Revise today's chapter",
            lambda: a.open_tutor(
                challenge["course_id"],
                challenge["lesson_id"],
                class_level,
                mode="revision",
            ),
            "tonal",
        ))
        col.add_widget(_label(
            "अध्याय यात्रा" if a.lang == "hi" else "Chapter journey",
            "19sp", bold=True))
        state_labels = {
            "completed": ("पूरा", "Completed"),
            "current": ("अभी सीख रहे हैं", "In progress"),
            "upcoming": ("आने वाली चुनौती", "Upcoming challenge"),
        }
        courses = a.db.study_courses(class_level)
        for item in journey:
            course = courses[item["course_id"]]
            state = state_labels[item["state"]][1 if a.lang == "en" else 0]
            chapter = item["chapter_title"]
            detail = (
                f"{state} · {round(item['progress'] * 100)}%"
                if a.lang == "en"
                else f"{state} · {round(item['progress'] * 100)}%"
            )
            card = ChapterCard(
                chapter,
                detail,
                lambda c=course, lesson_id=item["lesson_id"]:
                    a.open_study_material(c.id, lesson_id, class_level),
                completed=item["state"] == "completed",
            )
            col.add_widget(card)
            objective = item["objective"]
            col.add_widget(_label(
                ("अगला उद्देश्य: " if a.lang == "hi" else "Objective: ")
                + objective,
                "13sp",
            ))


class RewardsScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return "पुरस्कार" if _app().lang == "hi" else "Rewards"

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        class_level = student["class_level"]
        summary = a.db.rewards_summary(a.student_id)
        journey = a.db.learning_journey(
            a.student_id, class_level, a.lang)
        next_chapter = next(
            (item for item in journey if item["state"] != "completed"), None
        )
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(
            "तुम्हारी सीखने की उपलब्धियाँ" if a.lang == "hi"
            else "Your learning rewards",
            "20sp", bold=True))
        reward_grid = ResponsiveGrid(
            compact_columns=2, wide_columns=3, spacing=dp(8))
        metrics = (
            ("XP", summary["earned_xp"], (0.92, 0.91, 1, 1)),
            ("सिक्के" if a.lang == "hi" else "Coins",
             summary["earned_coins"], (1, 0.95, 0.83, 1)),
            ("सितारे" if a.lang == "hi" else "Stars",
             summary["stars"], (1, 0.91, 0.76, 1)),
        )
        for title, value, color in metrics:
            reward_grid.add_widget(ProgressCard(
                title, str(value),
                "सीखने से मिले" if a.lang == "hi" else "Earned through learning",
                fill_color=color,
            ))
        col.add_widget(reward_grid)
        col.add_widget(_label(
            "अगला सीखने का उद्देश्य" if a.lang == "hi"
            else "Next learning objective",
            "18sp", bold=True))
        if next_chapter:
            col.add_widget(ChapterCard(
                next_chapter["chapter_title"],
                next_chapter["objective"],
                lambda: a.open_study_material(
                    next_chapter["course_id"],
                    next_chapter["lesson_id"],
                    class_level,
                ),
            ))
        else:
            col.add_widget(_label(
                "इस कक्षा की सभी चुनौतियाँ पूरी हैं!" if a.lang == "hi"
                else "All current-class chapter quests are complete!",
                "15sp",
            ))
        col.add_widget(_label(
            "नए बैज" if a.lang == "hi" else "Achievements",
            "18sp", bold=True))
        badge_grid = ResponsiveGrid(
            compact_columns=2, wide_columns=3, spacing=dp(8))
        new_badges = {
            transaction["details"].get("badge_id")
            for transaction in summary["transactions"]
            if transaction["reward_type"] == "badge"
        }
        owned = set(summary["stats"]["badges"])
        for badge_id in ALL_BADGES:
            badge_grid.add_widget(AchievementBadge(
                a.tr(f"badge_{badge_id}"),
                unlocked=badge_id in owned,
                animate=badge_id in new_badges,
            ))
        col.add_widget(badge_grid)
        col.add_widget(_label(
            "हाल में सुधरे विचार" if a.lang == "hi"
            else "Concepts improved",
            "18sp", bold=True))
        if summary["concepts_improved"]:
            for concept in summary["concepts_improved"][:8]:
                col.add_widget(_label(
                    f"{concept['objective']} · {concept['status']}",
                    "14sp",
                ))
        else:
            col.add_widget(_label(
                "अध्याय अभ्यास के बाद यहाँ प्रगति दिखेगी।" if a.lang == "hi"
                else "Concept progress will appear here as you practise chapters.",
                "14sp",
            ))
        col.add_widget(_label(
            "पुरस्कार इतिहास" if a.lang == "hi" else "Reward history",
            "18sp", bold=True))
        for transaction in summary["transactions"][:10]:
            detail = transaction["details"]
            task = detail.get("task_key", transaction["reward_type"])
            col.add_widget(_label(
                f"+{transaction['xp']} XP · +{transaction['coins']} "
                + ("सिक्के" if a.lang == "hi" else "coins")
                + f" · {task}",
                "14sp",
            ))


class TeacherScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return _app().tr("teacher_view")

    def build_content(self, box):
        a = _app()
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        if not a.parent_dashboard_authorized:
            self._build_access_gate(col)
            return

        report = a.db.student_analytics(a.student_id, a.lang)
        col.add_widget(_label(
            ("परिवार / शिक्षक डैशबोर्ड · " if a.lang == "hi"
             else "Parent / teacher dashboard · ") + report["student_name"],
            "20sp", bold=True,
        ))
        col.add_widget(_label(
            "यह रिपोर्ट केवल इस डिवाइस पर चुने गए विद्यार्थी की है।"
            if a.lang == "hi"
            else "This report is limited to the currently selected student on this device.",
            "14sp",
        ))

        metrics = ResponsiveGrid(
            compact_columns=2, wide_columns=3, spacing=dp(8))
        metrics.add_widget(ProgressCard(
            "अध्याय पूरे" if a.lang == "hi" else "Chapters completed",
            f"{report['chapters_completed']} / {report['chapter_count']}",
            "अध्याय खुले" if a.lang == "hi" else f"{report['chapters_opened']} opened",
            fill_color=(0.89, 0.96, 1, 1),
        ))
        metrics.add_widget(ProgressCard(
            "अवधारणाएँ" if a.lang == "hi" else "Concepts learned",
            str(report["concepts_learned"]),
            f"{len(report['concepts_requiring_revision'])} "
            + ("दोहराने योग्य" if a.lang == "hi" else "to revisit"),
            fill_color=(0.93, 0.91, 1, 1),
        ))
        metrics.add_widget(ProgressCard(
            "अभ्यास" if a.lang == "hi" else "Practical activities",
            f"{report['practical_activities_completed']} / "
            f"{report['practical_activities_attempted']}",
            "पूरे / किए" if a.lang == "hi" else "completed / attempted",
            fill_color=(0.89, 0.97, 0.91, 1),
        ))
        quiz_accuracy = report["quiz_accuracy"]["percentage"]
        metrics.add_widget(ProgressCard(
            "क्विज़ सटीकता" if a.lang == "hi" else "Quiz accuracy",
            "—" if quiz_accuracy is None else f"{quiz_accuracy:g}%",
            f"{report['quiz_accuracy']['correct']} / "
            f"{report['quiz_accuracy']['attempts']} "
            + ("सही" if a.lang == "hi" else "correct"),
            fill_color=(1, 0.95, 0.83, 1),
        ))
        metrics.add_widget(ProgressCard(
            "सीखने का समय" if a.lang == "hi" else "Learning time",
            f"{report['time_spent_seconds'] // 60} "
            + ("मिनट" if a.lang == "hi" else "min"),
            f"{report['learning_streak']} "
            + ("दिन की लय" if a.lang == "hi" else "day streak"),
            fill_color=(1, 0.91, 0.89, 1),
        ))
        col.add_widget(metrics)

        col.add_widget(_label(
            "दैनिक लक्ष्य" if a.lang == "hi" else "Daily goal",
            "18sp", bold=True))
        col.add_widget(ProgressCard(
            f"{report['today_time_seconds'] // 60} / {report['daily_goal_minutes']} "
            + ("मिनट" if a.lang == "hi" else "minutes"),
            f"{report['daily_goal_percentage']}%",
            "आज का सक्रिय सीखने का समय" if a.lang == "hi"
            else "Active learning time today",
            progress=report["daily_goal_percentage"],
            fill_color=(0.89, 0.96, 1, 1),
        ))
        goal_row = ResponsiveGrid(
            compact_columns=3, wide_columns=3, spacing=dp(8))
        for minutes in (10, 20, 30):
            goal_row.add_widget(_button(
                f"{minutes} " + ("मिनट" if a.lang == "hi" else "min"),
                lambda value=minutes: self._set_goal(value),
                "filled" if minutes == report["daily_goal_minutes"] else "outlined",
            ))
        col.add_widget(goal_row)

        col.add_widget(_label(
            "विषय के अनुसार प्रगति" if a.lang == "hi" else "Subject progress",
            "18sp", bold=True))
        for subject in report["subject_progress"]:
            col.add_widget(ProgressCard(
                subject["subject_name"],
                f"{subject['completed']} / {subject['chapter_count']}",
                f"{subject['completion_percentage']:g}% "
                + ("पूरे" if a.lang == "hi" else "complete"),
                progress=subject["completion_percentage"],
                fill_color=(0.96, 0.95, 0.89, 1),
            ))

        col.add_widget(_label(
            "मज़बूत अवधारणाएँ" if a.lang == "hi" else "Strong concepts",
            "18sp", bold=True))
        for concept in report["strong_concepts"][:6]:
            col.add_widget(_label(concept["objective"], "14sp"))
        if not report["strong_concepts"]:
            col.add_widget(_label(
                "अभ्यास और जाँच के बाद यहाँ दिखेगा।" if a.lang == "hi"
                else "Concept strengths will appear after practice and checks.",
                "14sp",
            ))

        col.add_widget(_label(
            "दोहराने योग्य अवधारणाएँ" if a.lang == "hi"
            else "Concepts to reinforce",
            "18sp", bold=True))
        for concept in report["concepts_requiring_revision"][:6]:
            col.add_widget(_button(
                concept["objective"],
                lambda item=concept: self._open_chapter(report, item["chapter_id"]),
                "tonal",
            ))
        if not report["concepts_requiring_revision"]:
            col.add_widget(_label(
                "अभी दोहराने की कोई अवधारणा नहीं।" if a.lang == "hi"
                else "No concepts currently need revision.",
                "14sp",
            ))

        col.add_widget(_label(
            "अगले सुझाव" if a.lang == "hi" else "Recommendations",
            "18sp", bold=True))
        for recommendation in report["recommendations"][:6]:
            chapter_id = recommendation.get("chapter_id")
            col.add_widget(_button(
                recommendation["title"],
                lambda item=recommendation, cid=chapter_id:
                    self._open_recommendation(report, item, cid),
                "tonal",
            ))

        col.add_widget(_label(
            "हाल की सीखने की गतिविधियाँ" if a.lang == "hi"
            else "Recent learning activity",
            "18sp", bold=True))
        for activity in report["recent_activities"][:8]:
            title = activity["chapter_title"] or activity["activity_type"].replace("_", " ")
            col.add_widget(_label(
                f"{title}  ·  {activity['occurred_at'][:16]}",
                "14sp",
            ))
        col.add_widget(_button(
            "PIN बदलें" if a.lang == "hi" else "Change parent PIN",
            self._change_pin,
            "outlined",
        ))
        col.add_widget(_button(
            "लॉक करें" if a.lang == "hi" else "Lock dashboard",
            self._lock,
            "outlined",
        ))

    def _build_access_gate(self, col):
        a = _app()
        configured = a.db.parent_pin_configured(a.student_id)
        changing = configured and getattr(self, "_changing_pin", False)
        col.add_widget(_label(
            "माता-पिता / शिक्षक प्रवेश" if a.lang == "hi"
            else "Parent / teacher access",
            "20sp", bold=True))
        col.add_widget(_label(
            "केवल इस डिवाइस पर सुरक्षा के लिए 4–12 अंकों का PIN बनाएँ।"
            if a.lang == "hi"
            else "Set a 4–12 digit PIN to protect this dashboard on this device.",
            "14sp",
        ))
        hint_kwargs = {"font_name": font_for_fields()} if font_for_fields() else {}
        self.pin_field = MDTextField(
            MDTextFieldHintText(
                text=("PIN डालें" if a.lang == "hi" else
                      "Enter parent PIN" if configured else "Create parent PIN"),
                **hint_kwargs,
            ),
            mode="outlined",
            password=True,
            **hint_kwargs,
        )
        col.add_widget(self.pin_field)
        self.pin_confirm_field = None
        self.pin_new_field = None
        if changing:
            self.pin_new_field = MDTextField(
                MDTextFieldHintText(
                    text="नया PIN" if a.lang == "hi" else "New parent PIN",
                    **hint_kwargs,
                ),
                mode="outlined",
                password=True,
                **hint_kwargs,
            )
            col.add_widget(self.pin_new_field)
            self.pin_confirm_field = MDTextField(
                MDTextFieldHintText(
                    text="नया PIN दोहराएँ" if a.lang == "hi"
                    else "Confirm new parent PIN",
                    **hint_kwargs,
                ),
                mode="outlined",
                password=True,
                **hint_kwargs,
            )
            col.add_widget(self.pin_confirm_field)
        elif not configured:
            self.pin_confirm_field = MDTextField(
                MDTextFieldHintText(
                    text="PIN दोहराएँ" if a.lang == "hi" else "Confirm parent PIN",
                    **hint_kwargs,
                ),
                mode="outlined",
                password=True,
                **hint_kwargs,
            )
            col.add_widget(self.pin_confirm_field)
        self.pin_error = _label("", "14sp")
        col.add_widget(self.pin_error)
        col.add_widget(_button(
            ("सहेजें" if a.lang == "hi" else "Save new PIN") if changing
            else "खोलें" if configured and a.lang == "hi"
            else "Unlock dashboard" if configured
            else "PIN बनाएँ" if a.lang == "hi"
            else "Set PIN and continue",
            self._unlock,
        ))
        if changing:
            col.add_widget(_button(
                "रद्द करें" if a.lang == "hi" else "Cancel",
                self._cancel_pin_change,
                "text",
            ))

    def _unlock(self):
        a = _app()
        pin = (self.pin_field.text or "").strip()
        try:
            if a.db.parent_pin_configured(a.student_id):
                if not a.db.verify_parent_pin(a.student_id, pin):
                    self.pin_error.text = (
                        "PIN सही नहीं है।" if a.lang == "hi"
                        else "PIN is incorrect or temporarily locked."
                    )
                    return
                if getattr(self, "_changing_pin", False):
                    new_pin = (self.pin_new_field.text or "").strip()
                    confirmation = (self.pin_confirm_field.text or "").strip()
                    if new_pin != confirmation:
                        self.pin_error.text = (
                            "दोनों PIN मेल नहीं खाते।" if a.lang == "hi"
                            else "The new PIN entries do not match."
                        )
                        return
                    a.db.set_parent_pin(
                        a.student_id, new_pin, current_pin=pin
                    )
                    self._changing_pin = False
            else:
                confirmation = (self.pin_confirm_field.text or "").strip()
                if pin != confirmation:
                    self.pin_error.text = (
                        "दोनों PIN मेल नहीं खाते।" if a.lang == "hi"
                        else "The PIN entries do not match."
                    )
                    return
                a.db.set_parent_pin(a.student_id, pin)
        except ValueError as error:
            self.pin_error.text = str(error)
            return
        a.parent_dashboard_authorized = True
        self.on_pre_enter()

    def _change_pin(self):
        a = _app()
        self._changing_pin = True
        a.parent_dashboard_authorized = False
        self.on_pre_enter()

    def _cancel_pin_change(self):
        a = _app()
        self._changing_pin = False
        a.parent_dashboard_authorized = True
        self.on_pre_enter()

    def _set_goal(self, minutes):
        a = _app()
        a.db.set_learning_goal(a.student_id, minutes)
        self.on_pre_enter()

    def _open_chapter(self, report, chapter_id):
        chapter = next(
            (item for item in report["chapter_progress"]
             if item["chapter_id"] == chapter_id),
            None,
        )
        if chapter:
            _app().open_study_material(
                chapter["course_id"], chapter["lesson_id"],
                report["class_level"],
            )

    def _open_recommendation(self, report, item, chapter_id):
        a = _app()
        if item["kind"] == "next_chapter":
            a.open_study_material(
                item["course_id"], item["lesson_id"], report["class_level"])
        elif chapter_id:
            self._open_chapter(report, chapter_id)
        elif item["kind"] == "reinforcement":
            a.open_tutor(mode="revision")
        else:
            a.go(BOOKS)

    def _lock(self):
        a = _app()
        self._changing_pin = False
        a.parent_dashboard_authorized = False
        self.on_pre_enter()


class ProfileScreen(BaseScreen):
    back_to = HOME

    def _title(self):
        return _app().tr("profile")

    def build_content(self, box):
        a = _app()
        student = a.db.get_student(a.student_id)
        stats = a.db.get_stats(a.student_id)
        scroll, col = _scroll_col()
        box.add_widget(scroll)
        col.add_widget(_label(student["name"], "22sp"))
        col.add_widget(_label(a.tr("class_chip", n=student["class_level"])))
        col.add_widget(_label(a.tr("xp_label", xp=stats["xp"], level=level_for_xp(stats["xp"]))))
        col.add_widget(_label(a.tr("streak_label", n=stats["streak"]) + "  ·  " +
                              a.tr("coins_label", n=stats["coins"])))
        col.add_widget(_label(a.tr("badges"), "18sp"))
        if stats["badges"]:
            for bid in stats["badges"]:
                col.add_widget(_label(a.tr(f"badge_{bid}")))
        else:
            col.add_widget(_label(a.tr("no_badges")))
        url = a.platform_url
        if url and platform_health(url):
            col.add_widget(_label(a.tr("backend_ok")))
            cur = fetch_curriculum(url, api_key=a.api_key)
            if cur and cur.get("subjects"):
                col.add_widget(_label(", ".join(s.get("id", "") for s in cur["subjects"]), "14sp"))
        else:
            col.add_widget(_label(a.tr("backend_off")))
        row = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        for code in LANGS:
            row.add_widget(_button(lang_label(code), lambda c=code: self._lang(c), "outlined"))
        col.add_widget(row)
        col.add_widget(_button(
            ("कम एनिमेशन: चालू" if a.reduced_motion else "कम एनिमेशन: बंद")
            if a.lang == "hi"
            else ("Reduced motion: on" if a.reduced_motion else "Reduced motion: off"),
            self._toggle_reduced_motion,
            "tonal",
        ))

    def _lang(self, code):
        _app().set_lang(code, persist=True)
        self.on_pre_enter()

    def _toggle_reduced_motion(self):
        a = _app()
        a.set_reduced_motion(not a.reduced_motion)
        self.on_pre_enter()


SCREENS = (
    (WELCOME, WelcomeScreen),
    (HOME, HomeScreen),
    (BOOKS, BooksScreen),
    (STUDY, StudyMaterialScreen),
    (READER, ReaderScreen),
    (TUTOR, TutorScreen),
    (SCIENCE, ScienceScreen),
    (QUIZ, QuizScreen),
    (LAB, LabScreen),
    (PROGRESS, ProgressScreen),
    (LEARNING_MAP, LearningMapScreen),
    (REWARDS, RewardsScreen),
    (TEACHER, TeacherScreen),
    (PROFILE, ProfileScreen),
)
