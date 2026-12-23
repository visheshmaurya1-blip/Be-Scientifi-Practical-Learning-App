"""KivyMD 2 application: wires Database, sync, labs, quizzes and the platform backend."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from kivy.clock import Clock
from kivy.core.window import Window
from kivymd.app import MDApp
from kivymd.uix.screenmanager import MDScreenManager
from kivy.uix.screenmanager import NoTransition, SlideTransition

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "be_scientific"
if str(PKG) not in sys.path:
    sys.path.insert(0, str(PKG))

from bescientific.content import SUBJECTS, pick_quiz
from bescientific.db import Database
from bescientific.game import QUESTIONS_PER_RUN, QuizSession
from bescientific.i18n import DEFAULT_LANG, t
from bescientific.sync import SyncClient, SyncWorker
from bescientific.ui.theme import register_fonts
from navigation.routes import (HOME, LAB, QUIZ, READER, SCIENCE, STUDY, TUTOR,
                               TEACHER, WELCOME)
from .scenery import LOGO_IMAGE
from .screens import SCREENS


class BeScientificApp(MDApp):
    """Unified client. Optional env:

        BESCIENTIFIC_API_URL       FastAPI tutor/sync (be_scientific/server)
        BESCIENTIFIC_PLATFORM_URL  school platform (bescientific_backend)
        BESCIENTIFIC_API_KEY       shared secret
    """

    def __init__(self, db_path: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self._db_path = db_path
        self.lang = DEFAULT_LANG
        self.student_id: str | None = None
        self.current_experiment: str | None = None
        self.current_subject: str | None = None
        self.current_books_class: int | None = None
        self.current_study_class: int | None = None
        self.current_study_lesson: str | None = None
        self.current_tutor_class: int | None = None
        self.current_tutor_course: str | None = None
        self.current_tutor_lesson: str | None = None
        self.current_tutor_section: str | None = None
        self.current_tutor_mode: str | None = None
        self.quiz_session = None
        self.api_url: str | None = None
        self.api_key: str | None = None
        self.platform_url: str | None = None
        self.sync_worker: SyncWorker | None = None
        self.sync_enabled = False
        self.reduced_motion = False
        self.parent_dashboard_authorized = False
        self._learning_started_at: float | None = None
        self._learning_route: str | None = None

    def build(self):
        self.title = "Be Scientific"
        if LOGO_IMAGE:
            self.icon = LOGO_IMAGE
        Window.clearcolor = (0.92, 0.96, 1.0, 1)
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_keyboard)
        self.theme_cls.theme_style_switch_animation = False
        self.theme_cls.primary_palette = "Teal"
        self.theme_cls.theme_style = "Light"
        register_fonts(self.theme_cls)
        self.db = Database(self._db_path or os.path.join(self.user_data_dir, "bescientific.db"))
        self._load_settings()
        sm = MDScreenManager(
            size_hint=(1, 1),
            transition=SlideTransition(duration=0.22),
        )
        for name, cls in SCREENS:
            sm.add_widget(cls(name=name))
        sm.current = WELCOME
        self._setup_sync()
        return sm

    def on_start(self):
        def refresh_initial_screen(_dt):
            if not self.root:
                return
            welcome = self.root.get_screen(WELCOME)
            self.root.current = WELCOME
            welcome.on_pre_enter()

        Clock.schedule_once(refresh_initial_screen, 0)

    def _load_settings(self):
        cfg = {}
        path = os.path.join(self.user_data_dir, "settings.json")
        if os.path.exists(path):
            try:
                with open(path, encoding="utf8") as fh:
                    cfg = json.load(fh)
            except (OSError, ValueError):
                cfg = {}
        self.api_url = os.getenv("BESCIENTIFIC_API_URL") or cfg.get("api_url") or None
        self.api_key = os.getenv("BESCIENTIFIC_API_KEY") or cfg.get("api_key") or None
        self.platform_url = (os.getenv("BESCIENTIFIC_PLATFORM_URL") or cfg.get("platform_url")
                             or self.api_url)

    def _setup_sync(self):
        self.sync_enabled = bool(self.api_url)
        if not self.sync_enabled:
            return
        client = SyncClient(self.db, self.api_url, self.api_key)
        self.sync_worker = SyncWorker(client, interval=60.0, on_result=self._on_sync_result)
        self.sync_worker.start()

    def on_stop(self):
        self._flush_learning_time()
        if self.sync_worker:
            self.sync_worker.stop()
        self.db.close()

    def on_pause(self):
        self._flush_learning_time()
        return True

    def on_resume(self):
        self._start_learning_time(self.root.current if self.root else None)

    def _on_keyboard(self, _window, key, *_args):
        """Handle Android back button / Escape to navigate up the screen stack."""
        if key != 27 or not self.root:
            return False
        screen = self.root.current_screen
        back_to = getattr(screen, "back_to", None)
        if back_to:
            self.go(back_to, "right")
            return True
        if self.root.current == HOME:
            # Move to background on Android rather than crashing/closing abruptly
            try:
                from jnius import autoclass
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                activity.moveTaskToBack(True)
                return True
            except Exception:
                return False
        return False

    def tr(self, key: str, **fmt) -> str:
        return t(key, self.lang, **fmt)

    def go(self, screen: str, direction: str = "left"):
        self._flush_learning_time()
        if screen != TEACHER:
            self.parent_dashboard_authorized = False
        self.root.transition = (
            NoTransition()
            if self.reduced_motion
            else SlideTransition(direction=direction, duration=0.22)
        )
        self.root.current = screen
        self._start_learning_time(screen)

    def _start_learning_time(self, screen: str | None) -> None:
        tracked = {STUDY, READER, TUTOR, LAB, QUIZ, SCIENCE}
        if self.student_id is not None and screen in tracked:
            self._learning_route = screen
            self._learning_started_at = time.monotonic()
        else:
            self._learning_route = None
            self._learning_started_at = None

    def _flush_learning_time(self) -> None:
        started = self._learning_started_at
        route = self._learning_route
        self._learning_started_at = None
        self._learning_route = None
        if started is None or route is None or self.student_id is None:
            return
        remaining = int(time.monotonic() - started)
        student = self.db.get_student(self.student_id)
        class_level = self.current_study_class or student["class_level"]
        course_id = self.current_subject
        lesson_id = self.current_study_lesson
        while remaining:
            segment = min(remaining, 1800)
            self.db.record_learning_time(
                self.student_id, segment, route, course_id, lesson_id,
                class_level,
            )
            remaining -= segment
        if self.sync_worker:
            self.sync_worker.trigger()

    def set_reduced_motion(self, enabled: bool) -> None:
        self.reduced_motion = bool(enabled)

    def set_lang(self, code: str, persist: bool = False):
        self.lang = code
        if persist and self.student_id:
            self.db.set_student_lang(self.student_id, code)
            self.request_sync()

    def login(self, student_id: str):
        self.student_id = student_id
        self.lang = self.db.get_student(student_id)["lang"]
        self.current_books_class = self.db.get_student(student_id)["class_level"]
        self.go(HOME)

    def logout(self):
        self.student_id = None
        self.go(WELCOME, "right")

    def open_experiment(self, experiment_id: str):
        self.current_experiment = experiment_id
        self.go(LAB)

    def open_subject(self, subject_id: str):
        self.current_subject = subject_id
        if subject_id == "science":
            self.go(SCIENCE)
        else:
            self.start_quiz(subject_id)

    def open_study_material(
        self,
        subject_id: str,
        lesson_id: str | None = None,
        class_level: int | None = None,
    ):
        student = self.db.get_student(self.student_id)
        class_level = class_level or student["class_level"]
        self.current_subject = subject_id
        self.current_study_class = class_level
        self.current_study_lesson = lesson_id
        if lesson_id is not None and self.student_id is not None:
            self.db.record_lesson_open(
                self.student_id, subject_id, lesson_id, class_level)
        self.go(STUDY)

    def open_reader(self):
        if self.student_id is not None and self.current_subject is not None:
            class_level = (
                self.current_study_class
                or self.db.get_student(self.student_id)["class_level"]
            )
            self.db.record_book_open(
                self.student_id,
                self.current_subject,
                class_level,
            )
            lesson_id = self.current_study_lesson
            if lesson_id is not None:
                state = self.db.reader_state(
                    self.student_id, self.current_subject, lesson_id, class_level)
                self.db.save_reader_state(
                    self.student_id,
                    self.current_subject,
                    lesson_id,
                    class_level,
                    state["last_page"],
                    state["bookmarked"],
                )
            self.go(READER)

    def open_tutor(
        self,
        course_id: str | None = None,
        lesson_id: str | None = None,
        class_level: int | None = None,
        section_type: str | None = None,
        mode: str | None = None,
    ):
        if course_id is not None:
            self.current_tutor_course = course_id
        if lesson_id is not None or course_id is not None:
            self.current_tutor_lesson = lesson_id
        if section_type is not None or lesson_id is not None:
            self.current_tutor_section = section_type
        if mode is not None:
            self.current_tutor_mode = mode
        student = self.db.get_student(self.student_id) if self.student_id else None
        self.current_tutor_class = (
            class_level or (self.current_study_class if course_id is not None else None)
            or (student["class_level"] if student else None)
        )
        self.go(TUTOR)

    def start_quiz(self, subject_id: str):
        student = self.db.get_student(self.student_id)
        skill_id = SUBJECTS[subject_id].skill_id
        questions = pick_quiz(subject_id, student["class_level"], QUESTIONS_PER_RUN)
        self.current_subject = subject_id
        self.quiz_session = QuizSession(questions, skill_id=skill_id, subject_id=subject_id)
        self.go(QUIZ)

    def request_sync(self, manual: bool = False):
        if self.sync_worker:
            self.sync_worker.trigger()
        elif manual:
            self._on_sync_result(None)

    def _on_sync_result(self, result):
        def ui(_dt):
            home = self.root.get_screen(HOME) if self.root else None
            if home is None or not hasattr(home, "refresh_sync_label"):
                return
            if result is None:
                msg = None
            elif result.ok and result.sent:
                msg = self.tr("sync_ok_n", n=result.sent)
            elif result.ok:
                msg = None
            else:
                msg = self.tr("sync_offline")
            home.refresh_sync_label(msg)
        Clock.schedule_once(ui)
