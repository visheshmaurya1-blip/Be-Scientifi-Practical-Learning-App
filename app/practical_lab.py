"""Reusable Kivy renderer for the offline practical-lab simulation engine."""
from __future__ import annotations

from collections.abc import Callable

from kivy.animation import Animation
from kivy.metrics import dp, sp
from kivy.uix.gridlayout import GridLayout
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout

from .visuals import VirtualObjectIcon
from kivymd.uix.label import MDLabel

from bescientific.labs.practical import (
    CalculationRule,
    ClassificationRule,
    CountRule,
    LabConfig,
    LabLevel,
    LabResult,
    MatchingRule,
    SequenceRule,
    Simulation,
)
from bescientific.ui.theme import font_for_fields
from .components import PrimaryButton, RoundedPanel


_CATEGORY_LABELS = {
    "float": ("Float", "तैरता है"),
    "sink": ("Sink", "डूबता है"),
    "attracted": ("Attracted", "आकर्षित"),
    "not_attracted": ("Not attracted", "आकर्षित नहीं"),
    "living": ("Living", "सजीव"),
    "non_living": ("Non-living", "निर्जीव"),
}
_LEVEL_LABELS = {
    "easy": ("Easy", "आसान"),
    "steady": ("Steady", "अभ्यास"),
    "challenge": ("Challenge", "चुनौती"),
}


def _label(text: str, size: int = 16, bold: bool = False) -> MDLabel:
    kwargs = {}
    font = font_for_fields()
    if font:
        kwargs["font_name"] = font
    return MDLabel(
        text=text,
        adaptive_height=True,
        font_size=sp(size),
        bold=bold,
        theme_text_color="Custom",
        text_color=(0.10, 0.17, 0.23, 1),
        **kwargs,
    )


class VirtualPracticalLab(RoundedPanel):
    """Touch-friendly simulation view; all outcome logic lives in Simulation."""

    def __init__(
        self,
        config: LabConfig,
        language: str = "en",
        progress: dict | None = None,
        on_progress: Callable[
            [LabConfig, LabLevel, LabResult], dict | None
        ] | None = None,
        on_complete: Callable[[LabConfig, LabLevel], None] | None = None,
        **kwargs,
    ):
        if language not in {"en", "hi"}:
            raise ValueError(f"Unsupported lab language: {language}")
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("padding", dp(14))
        kwargs.setdefault("spacing", dp(10))
        kwargs.setdefault("fill_color", (1, 1, 1, 0.98))
        super().__init__(**kwargs)
        self.bind(minimum_height=self.setter("height"))
        self.config = config
        self.language = language
        self.simulation = Simulation(config, language=language)
        self.progress = progress or {}
        self.on_progress = on_progress
        self.on_complete = on_complete
        self._render()

    def _text(self, english: str, hindi: str) -> str:
        return english if self.language == "en" else hindi

    def _object_label(self, object_id: str) -> str:
        item = next(obj for obj in self.config.objects if obj.object_id == object_id)
        return item.label_en if self.language == "en" else item.label_hi

    def _add_button(self, parent, text: str, callback, style: str = "outlined"):
        parent.add_widget(PrimaryButton(
            text,
            callback,
            style=style,
            size_hint_x=1,
            height=dp(50),
        ))

    def _grid(self, columns: int = 2) -> GridLayout:
        grid = GridLayout(
            cols=columns,
            spacing=dp(8),
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter("height"))
        self.add_widget(grid)
        return grid

    def _object_button(self, grid, item, callback, selected: bool) -> None:
        row = MDBoxLayout(
            orientation="horizontal",
            adaptive_height=True,
            spacing=dp(5),
        )
        grid.add_widget(row)
        row.add_widget(VirtualObjectIcon(
            kind=item.visual_id,
            size_hint=(None, None),
            size=(dp(42), dp(42)),
        ))
        self._add_button(
            row,
            item.label_en if self.language == "en" else item.label_hi,
            callback,
            "filled" if selected else "outlined",
        )

    def _render(self) -> None:
        self.clear_widgets()
        english = self.language == "en"
        title = self.config.title_en if english else self.config.title_hi
        instructions = (
            self.config.instructions_en if english
            else self.config.instructions_hi
        )
        self.add_widget(_label(title, 19, True))
        self.add_widget(_label(instructions, 15))
        self.add_widget(_label(
            self.config.virtual_notice_en if english
            else self.config.virtual_notice_hi,
            13,
        ))
        self.add_widget(_label(
            self.config.safety_en if english else self.config.safety_hi,
            13,
        ))

        levels = MDBoxLayout(
            orientation="horizontal",
            adaptive_height=True,
            spacing=dp(6),
        )
        self.add_widget(levels)
        for level in self.config.levels:
            label = _LEVEL_LABELS[level.level_id][0 if english else 1]
            self._add_button(
                levels,
                label,
                lambda level_id=level.level_id: self._set_level(level_id),
                "filled" if level.level_id == self.simulation.level.level_id
                else "outlined",
            )

        level = self.simulation.level
        self.add_widget(_label(
            level.prompt_en if english else level.prompt_hi, 17, True))
        self.add_widget(_label(
            (level.objective_en if english else level.objective_hi), 14))
        self._render_interaction(level.rule)
        preview = self.simulation.preview()
        if preview:
            self.add_widget(_label(preview, 15, True))

        state = self.simulation.state
        if isinstance(level.rule, CountRule):
            self.add_widget(_label(
                (f"Count selected: {len(state.selected_ids)}" if english
                 else f"चुनी गई गोटियाँ: {len(state.selected_ids)}"),
                14,
            ))
        if isinstance(level.rule, SequenceRule):
            sequence = " → ".join(self._object_label(item) for item in state.order)
            self.add_widget(_label(
                (f"Your order: {sequence or '—'}" if english
                 else f"आपका क्रम: {sequence or '—'}"),
                14,
            ))
        if state.feedback:
            self.add_widget(_label(state.feedback, 15, True))
        attempts = max(self.progress.get("attempts", 0), state.attempts)
        completed = bool(self.progress.get("completed")) or state.completed
        self.add_widget(_label(
            (f"Saved tries: {attempts} · "
             f"{'Completed' if completed else 'Keep exploring'}" if english
             else f"सहेजे प्रयास: {attempts} · "
             f"{'पूरा हुआ' if completed else 'सीखते रहें'}"),
            13,
        ))

        actions = MDBoxLayout(
            orientation="horizontal",
            adaptive_height=True,
            spacing=dp(8),
        )
        self.add_widget(actions)
        self._add_button(
            actions,
            "Check result" if english else "परिणाम जाँचें",
            self._submit,
            "filled",
        )
        self._add_button(
            actions,
            "Replay" if english else "फिर से करें",
            self._reset,
            "tonal",
        )

    def _render_interaction(self, rule) -> None:
        english = self.language == "en"
        state = self.simulation.state
        if isinstance(rule, ClassificationRule):
            for object_id, _ in rule.assignments:
                row = MDBoxLayout(
                    orientation="horizontal",
                    adaptive_height=True,
                    spacing=dp(6),
                )
                self.add_widget(row)
                item = next(
                    obj for obj in self.config.objects
                    if obj.object_id == object_id
                )
                row.add_widget(VirtualObjectIcon(
                    kind=item.visual_id,
                    size_hint=(None, None),
                    size=(dp(42), dp(42)),
                ))
                row.add_widget(_label(self._object_label(object_id), 14, True))
                for category in rule.categories:
                    pair = _CATEGORY_LABELS.get(category, (category, category))
                    text = pair[0 if english else 1]
                    self._add_button(
                        row,
                        text,
                        lambda oid=object_id, value=category:
                            self._place(oid, value),
                        "filled" if state.placements.get(object_id) == category
                        else "outlined",
                    )
            return

        if isinstance(rule, CalculationRule):
            maximum = max(rule.expected + 3, 5)
            minimum = max(0, rule.expected - 2)
            answers = range(minimum, maximum + 1)
            grid = self._grid()
            for answer in answers:
                self._add_button(
                    grid,
                    str(answer),
                    lambda value=answer: self._answer(value),
                    "filled" if state.answer == answer else "outlined",
                )
            return

        if isinstance(rule, MatchingRule):
            left_grid = self._grid()
            right_grid = self._grid()
            for left_id, _ in rule.pairs:
                item = next(
                    obj for obj in self.config.objects
                    if obj.object_id == left_id
                )
                self._object_button(
                    left_grid,
                    item,
                    lambda value=left_id: self._tap(value),
                    state.first_match_id == left_id or left_id in state.matches,
                )
            for _, right_id in rule.pairs:
                item = next(
                    obj for obj in self.config.objects
                    if obj.object_id == right_id
                )
                self._object_button(
                    right_grid,
                    item,
                    lambda value=right_id: self._tap(value),
                    right_id in state.matches.values(),
                )
            self.add_widget(_label(
                "Tap one card from each column to match."
                if english else "मिलान के लिए दोनों स्तंभों से एक-एक कार्ड छुएँ।",
                13,
            ))
            return

        grid = self._grid()
        for item in self.config.objects:
            selected = (
                item.object_id in state.selected_ids
                or item.object_id in state.order
            )
            self._object_button(
                grid,
                item,
                lambda object_id=item.object_id: self._tap(object_id),
                selected,
            )

    def _set_level(self, level_id: str) -> None:
        self.simulation.set_level(level_id)
        self._render()

    def _tap(self, object_id: str) -> None:
        rule = self.simulation.level.rule
        if isinstance(rule, MatchingRule):
            left = {item for item, _ in rule.pairs}
            right = {item for _, item in rule.pairs}
            if object_id in right and self.simulation.state.first_match_id:
                self.simulation.match(
                    self.simulation.state.first_match_id, object_id)
                self.simulation.state.first_match_id = None
            elif object_id in left:
                self.simulation.tap(object_id)
        else:
            self.simulation.tap(object_id)
        self._render()

    def _place(self, object_id: str, category: str) -> None:
        self.simulation.place(object_id, category)
        self._render()

    def _answer(self, answer: int) -> None:
        self.simulation.set_answer(answer)
        self._render()

    def _submit(self) -> None:
        was_completed = self.simulation.state.completed
        result = self.simulation.submit()
        if self.on_progress is not None and not was_completed:
            saved = self.on_progress(self.config, self.simulation.level, result)
            if saved is not None:
                self.progress = saved
        if result.completed and not was_completed and self.on_complete is not None:
            self.on_complete(self.config, self.simulation.level)
        self._render()
        app = MDApp.get_running_app()
        if result.completed and not getattr(app, "reduced_motion", False):
            Animation.cancel_all(self, "opacity")
            (Animation(opacity=0.74, duration=0.08)
             + Animation(opacity=1, duration=0.18)).start(self)

    def _reset(self) -> None:
        self.simulation.reset()
        self._render()
