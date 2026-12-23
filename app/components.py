"""Reusable, touch-friendly components for the KivyMD 2 student experience."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import (Color, Ellipse, Line, PopMatrix, PushMatrix,
                           Rotate, RoundedRectangle, Scale)
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel

from bescientific.ui.theme import font_for_fields
from .visuals import LearningSymbol

TEXT = (0.10, 0.17, 0.23, 1)
MUTED = (0.34, 0.42, 0.48, 1)
WHITE = (1, 1, 1, 0.97)
PASTELS = (
    (0.91, 0.96, 1.0, 1),
    (1.0, 0.94, 0.88, 1),
    (0.91, 0.97, 0.91, 1),
    (0.98, 0.92, 0.96, 1),
    (0.96, 0.95, 0.86, 1),
)


def _label(text: str, size: float = 16, **kwargs) -> MDLabel:
    kwargs.setdefault("theme_text_color", "Custom")
    kwargs.setdefault("text_color", kwargs.pop("color", TEXT))
    kwargs.setdefault("theme_font_size", "Custom")
    font_name = font_for_fields()
    if font_name:
        kwargs.setdefault("font_name", font_name)
    return MDLabel(
        text=text,
        adaptive_height=True,
        font_size=sp(size),
        **kwargs,
    )


def _motion_enabled() -> bool:
    app = MDApp.get_running_app()
    return not getattr(app, "reduced_motion", False)


class PrimaryButton(MDButton):
    """Consistent button with a small press response and a real action."""

    def __init__(
        self,
        text: str,
        on_release: Callable[[], None] | None = None,
        style: str = "filled",
        **kwargs,
    ):
        font_name = font_for_fields()
        text_kwargs = {"font_name": font_name} if font_name else {}
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(48))
        super().__init__(
            MDButtonText(text=text, **text_kwargs),
            style=style,
            **kwargs,
        )
        self.bind(on_press=self._animate_press, on_release=self._animate_release)
        if on_release is not None:
            self.bind(on_release=lambda *_: on_release())

    def _animate_press(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=0.82, duration=0.07).start(self)

    def _animate_release(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=1, duration=0.12).start(self)


class RoundedPanel(MDBoxLayout):
    """Pastel-backed panel that follows its Kivy layout geometry."""

    def __init__(self, fill_color=WHITE, border_color=(0.86, 0.89, 0.90, 1), **kwargs):
        self.fill_color = fill_color
        self.border_color = border_color
        super().__init__(**kwargs)
        self.bind(pos=self._draw_panel, size=self._draw_panel)
        self._draw_panel()

    def _draw_panel(self, *_):
        if self.width <= 0 or self.height <= 0:
            return
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self.fill_color)
            RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[(dp(20), dp(20))],
            )
            Color(*self.border_color)
            Line(
                rounded_rectangle=(self.x, self.y, self.width, self.height, dp(20)),
                width=dp(1),
            )


class PressableCard(ButtonBehavior, RoundedPanel):
    def __init__(self, on_release: Callable[[], None] | None = None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(14))
        kwargs.setdefault("spacing", dp(8))
        super().__init__(**kwargs)
        self.bind(on_press=self._animate_press, on_release=self._animate_release)
        if on_release is not None:
            self.bind(on_release=lambda *_: on_release())

    def _animate_press(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=0.84, duration=0.07).start(self)

    def _animate_release(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=1, duration=0.14).start(self)


class SubjectCard(PressableCard):
    def __init__(
        self,
        title: str,
        subtitle: str,
        kind: str,
        on_select: Callable[[], None],
        fill_color=PASTELS[0],
        **kwargs,
    ):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(174))
        super().__init__(
            on_release=on_select,
            fill_color=fill_color,
            border_color=(0.88, 0.90, 0.92, 1),
            **kwargs,
        )
        self.add_widget(LearningSymbol(
            kind=kind,
            size_hint=(None, None),
            size=(dp(58), dp(58)),
        ))
        self.add_widget(_label(title, 18, bold=True))
        self.add_widget(_label(subtitle, 13, color=MUTED))


class BookCoverArt(RoundedPanel):
    def __init__(
        self,
        book_title: str,
        subject_title: str,
        class_level: int,
        kind: str,
        fill_color=PASTELS[0],
        class_label: str | None = None,
        **kwargs,
    ):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(14))
        kwargs.setdefault("spacing", dp(8))
        super().__init__(
            fill_color=fill_color,
            border_color=(0.82, 0.86, 0.89, 1),
            **kwargs,
        )
        self.add_widget(LearningSymbol(
            kind=kind,
            size_hint=(None, None),
            size=(dp(68), dp(68)),
        ))
        self.add_widget(_label(book_title, 18, bold=True))
        self.add_widget(_label(subject_title, 13, color=MUTED))
        self.add_widget(_label(class_label or f"Class {class_level}", 12, color=MUTED))


class BookCover(PressableCard):
    def __init__(
        self,
        book_title: str,
        subject_title: str,
        class_level: int,
        kind: str,
        opened: int,
        total: int,
        on_select: Callable[[], None],
        fill_color=PASTELS[0],
        class_label: str | None = None,
        offline_label: str = "Available offline",
        progress_label: str = "chapters opened",
        **kwargs,
    ):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(260))
        kwargs.setdefault("padding", dp(9))
        kwargs.setdefault("spacing", dp(6))
        super().__init__(
            on_release=on_select,
            fill_color=(1, 1, 1, 0.98),
            border_color=(0.88, 0.90, 0.92, 1),
            **kwargs,
        )
        self.add_widget(BookCoverArt(
            book_title,
            subject_title,
            class_level,
            kind,
            fill_color=fill_color,
            class_label=class_label,
            size_hint_y=None,
            height=dp(166),
            padding=dp(10),
            spacing=dp(4),
        ))
        self.add_widget(_label(f"{opened} / {total} {progress_label}", 12, color=MUTED))
        from kivymd.uix.progressindicator import MDLinearProgressIndicator

        progress_bar = MDLinearProgressIndicator(size_hint_y=None, height=dp(6))
        ratio = (opened / total * 100) if total else 0
        progress_bar.value = max(0, min(100, ratio))
        self.add_widget(progress_bar)
        self.add_widget(_label(f"●  {offline_label}", 11, color=(0.17, 0.52, 0.36, 1)))


class FlipLayer(FloatLayout):
    flip_scale = NumericProperty(1)
    flip_angle = NumericProperty(0)

    def __init__(self, hinge: str = "left", **kwargs):
        self.hinge = hinge
        super().__init__(**kwargs)
        self.bind(
            pos=self._draw_transform,
            size=self._draw_transform,
            flip_scale=self._draw_transform,
            flip_angle=self._draw_transform,
        )
        self._draw_transform()

    def _draw_transform(self, *_):
        if self.width <= 0 or self.height <= 0:
            return
        origin_x = self.x if self.hinge == "left" else self.right
        self.canvas.before.clear()
        self.canvas.after.clear()
        with self.canvas.before:
            Color(0.10, 0.14, 0.18, 0.08 + (1 - self.flip_scale) * 0.12)
            RoundedRectangle(
                pos=(self.x + dp(5), self.y - dp(4)),
                size=self.size,
                radius=[(dp(16), dp(16))],
            )
            PushMatrix()
            Rotate(
                angle=self.flip_angle,
                origin=(origin_x, self.center_y),
            )
            Scale(
                x=self.flip_scale,
                y=1,
                z=1,
                origin=(origin_x, self.center_y, 0),
            )
        with self.canvas.after:
            PopMatrix()

    def flip(self, on_folded: Callable[[], None] | None = None):
        if not _motion_enabled():
            if on_folded is not None:
                on_folded()
            return
        Animation.cancel_all(self, "flip_scale", "flip_angle")
        fold = Animation(
            flip_scale=0.035,
            flip_angle=2.5,
            duration=0.16,
            t="in_quad",
        )

        def unfold(_animation, _widget):
            if on_folded is not None:
                on_folded()
            Animation(
                flip_scale=1,
                flip_angle=0,
                duration=0.18,
                t="out_quad",
            ).start(self)

        fold.bind(on_complete=unfold)
        fold.start(self)


class BookOpeningOverlay(FloatLayout):
    def __init__(
        self,
        course,
        class_level: int,
        lang: str,
        on_complete: Callable[[], None],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.course = course
        self.class_level = class_level
        self.lang = lang
        self.on_complete = on_complete
        with self.canvas.before:
            Color(0.06, 0.10, 0.16, 0.48)
            self._scrim = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_scrim, size=self._update_scrim)

        self.spread = MDBoxLayout(
            orientation="horizontal",
            size_hint=(None, None),
            size=(dp(330), dp(370)),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            spacing=dp(2),
        )
        left_page = RoundedPanel(
            orientation="vertical",
            fill_color=(0.99, 0.98, 0.93, 1),
            padding=dp(16),
            size_hint_x=1,
        )
        left_page.add_widget(_label(
            "A new adventure" if lang == "en" else "एक नया सफ़र",
            18, bold=True))
        left_page.add_widget(LearningSymbol(
            kind=course.id, size_hint=(None, None), size=(dp(84), dp(84))))
        left_page.add_widget(_label(
            course.title_hi if lang == "hi" else course.title_en,
            14, color=MUTED))
        self.spread.add_widget(left_page)

        right_page = RoundedPanel(
            orientation="vertical",
            fill_color=(1, 1, 1, 1),
            padding=dp(16),
            spacing=dp(8),
            size_hint_x=1,
        )
        right_page.add_widget(_label(
            "विषय सूची" if lang == "hi" else "CONTENTS",
            16, bold=True))
        for index, lesson in enumerate(course.lessons[:5], 1):
            chapter = lesson.chapter_hi if lang == "hi" else lesson.chapter_en
            right_page.add_widget(_label(f"{index}. {chapter}", 12, color=MUTED))
        if len(course.lessons) > 5:
            right_page.add_widget(_label(
                f"+ {len(course.lessons) - 5} " +
                ("और अध्याय" if lang == "hi" else "more chapters"),
                12, color=MUTED))
        self.spread.add_widget(right_page)
        self.add_widget(self.spread)

        self.page_layer = FlipLayer(
            hinge="left",
            size_hint=(None, None),
            size=(dp(165), dp(370)),
            pos_hint={"center_x": 0.666, "center_y": 0.5},
            opacity=0,
        )
        page = RoundedPanel(
            orientation="vertical",
            fill_color=(1, 1, 1, 1),
            padding=dp(16),
            spacing=dp(10),
        )
        page.add_widget(_label(
            "अध्याय खुल रहे हैं" if lang == "hi" else "Opening chapters",
            15, bold=True))
        page.add_widget(_label(
            "पढ़ने के लिए तैयार" if lang == "hi" else "Ready to explore",
            12, color=MUTED))
        self.page_layer.add_widget(page)
        self.add_widget(self.page_layer)

        self.cover_layer = FlipLayer(
            hinge="left",
            size_hint=(None, None),
            size=(dp(292), dp(360)),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        book_title = course.book_hi if lang == "hi" else course.book_en
        subject_title = course.title_hi if lang == "hi" else course.title_en
        cover = BookCoverArt(
            book_title,
            subject_title,
            class_level,
            course.id,
            fill_color=PASTELS[sum(ord(ch) for ch in course.id) % len(PASTELS)],
            padding=dp(22),
            class_label=(f"कक्षा {class_level}" if lang == "hi" else f"Class {class_level}"),
        )
        self.cover_layer.add_widget(cover)
        self.add_widget(self.cover_layer)

    def _update_scrim(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size

    def open(self):
        if not _motion_enabled():
            self._finish()
            return

        def open_pages():
            self.cover_layer.opacity = 0
            self.page_layer.opacity = 1
            self.page_layer.flip(self._finish)

        Clock.schedule_once(lambda _dt: self.cover_layer.flip(open_pages), 0.08)

    def _finish(self):
        if self.parent is not None:
            self.parent.remove_widget(self)
        self.on_complete()


class ChapterCard(PressableCard):
    def __init__(
        self,
        title: str,
        subtitle: str,
        on_select: Callable[[], None],
        completed: bool = False,
        **kwargs,
    ):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(94))
        super().__init__(
            on_release=on_select,
            fill_color=(0.97, 0.99, 0.98, 1),
            **kwargs,
        )
        marker = _label("✓" if completed else "›", 24, bold=True,
                        color=(0.15, 0.58, 0.39, 1) if completed else MUTED,
                        size_hint_x=None, width=dp(28), halign="center")
        self.add_widget(marker)
        details = MDBoxLayout(
            orientation="vertical",
            spacing=dp(3),
            adaptive_height=True,
            pos_hint={"center_y": 0.5},
        )
        details.add_widget(_label(title, 16, bold=True))
        details.add_widget(_label(subtitle, 13, color=MUTED))
        self.add_widget(details)


class ProgressCard(RoundedPanel):
    def __init__(
        self,
        title: str,
        value: str,
        detail: str = "",
        fill_color=WHITE,
        progress: float | None = None,
        **kwargs,
    ):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(126) if progress is not None else dp(106))
        kwargs.setdefault("padding", dp(12))
        kwargs.setdefault("spacing", dp(4))
        super().__init__(fill_color=fill_color, **kwargs)
        self.add_widget(_label(title, 13, color=MUTED))
        self.add_widget(_label(value, 21, bold=True))
        if detail:
            self.add_widget(_label(detail, 12, color=MUTED))
        if progress is not None:
            from kivymd.uix.progressindicator import MDLinearProgressIndicator

            bar = MDLinearProgressIndicator(size_hint_y=None, height=dp(7))
            target = max(0, min(100, progress))
            self.add_widget(bar)
            if _motion_enabled():
                Clock.schedule_once(
                    lambda _dt: Animation(value=target, duration=0.45).start(bar),
                    0,
                )
            else:
                bar.value = target


class AchievementBadge(RoundedPanel):
    def __init__(self, title: str, unlocked: bool, animate: bool = False, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(52))
        kwargs.setdefault("padding", (dp(10), dp(6)))
        kwargs.setdefault("spacing", dp(8))
        super().__init__(
            fill_color=(1.0, 0.96, 0.82, 1) if unlocked else (0.95, 0.96, 0.96, 1),
            border_color=(0.94, 0.83, 0.53, 1) if unlocked else (0.88, 0.90, 0.91, 1),
            **kwargs,
        )
        self.add_widget(_label("★" if unlocked else "·", 19, bold=True,
                              color=(0.72, 0.48, 0.08, 1) if unlocked else MUTED,
                              size_hint_x=None, width=dp(22), halign="center"))
        self.add_widget(_label(title, 12, bold=unlocked, color=TEXT if unlocked else MUTED))
        if unlocked and animate and _motion_enabled():
            self.opacity = 0
            Clock.schedule_once(
                lambda _dt: Animation(opacity=1, duration=0.28).start(self),
                0,
            )


class StudentAvatar(MDBoxLayout):
    def __init__(self, name: str, size: float = 74, **kwargs):
        self.name = name
        self.avatar_size = dp(size)
        super().__init__(
            size_hint=(None, None),
            size=(self.avatar_size, self.avatar_size),
            **kwargs,
        )
        self.bind(pos=self._draw_avatar, size=self._draw_avatar)
        initials = "".join(part[0] for part in name.split()[:2]).upper() or "?"
        self.add_widget(_label(initials, 24, bold=True, color=(1, 1, 1, 1),
                               halign="center", valign="middle"))
        self._draw_avatar()

    def _draw_avatar(self, *_):
        if self.width <= 0 or self.height <= 0:
            return
        palette = ((0.35, 0.56, 0.84, 1), (0.87, 0.48, 0.43, 1),
                   (0.42, 0.65, 0.49, 1), (0.59, 0.48, 0.75, 1))
        color = palette[sum(ord(char) for char in self.name) % len(palette)]
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*color)
            Ellipse(pos=self.pos, size=self.size)


class TutorButton(ButtonBehavior, MDBoxLayout):
    def __init__(self, on_release: Callable[[], None], **kwargs):
        super().__init__(
            orientation="vertical",
            size_hint=(None, None),
            size=(dp(66), dp(66)),
            pos_hint={"right": 0.97, "y": 0.11},
            padding=dp(4),
            **kwargs,
        )
        with self.canvas.before:
            Color(0.20, 0.48, 0.76, 0.98)
            self._background = Ellipse()
        self.bind(pos=self._update_background, size=self._update_background)
        self.add_widget(LearningSymbol(
            kind="bunny",
            size_hint=(None, None),
            size=(dp(56), dp(56)),
        ))
        self.bind(on_press=self._animate_press, on_release=self._animate_release)
        self.bind(on_release=lambda *_: on_release())
        self._update_background()

    def _update_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size

    def _animate_press(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=0.8, duration=0.07).start(self)

    def _animate_release(self, *_):
        if not _motion_enabled():
            return
        Animation.cancel_all(self, "opacity")
        Animation(opacity=1, duration=0.14).start(self)


class BottomNavigationBar(RoundedPanel):
    def __init__(
        self,
        items: Sequence[tuple[str, bool, Callable[[], None]]],
        **kwargs,
    ):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(58))
        kwargs.setdefault("padding", (dp(4), dp(5)))
        kwargs.setdefault("spacing", dp(2))
        super().__init__(
            fill_color=(1, 1, 1, 0.98),
            border_color=(0.87, 0.90, 0.92, 1),
            **kwargs,
        )
        for label, active, action in items:
            self.add_widget(PrimaryButton(
                text=label,
                on_release=action,
                style="tonal" if active else "text",
                size_hint_x=1,
                height=dp(46),
            ))
