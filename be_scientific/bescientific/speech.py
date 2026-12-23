"""Optional offline-device text-to-speech controls."""
from __future__ import annotations

import inspect


class SpeechController:
    def __init__(self, backend=None):
        self.backend = backend
        self.text = ""
        self.language = "en"
        self.rate = 1.0
        self.paused = False
        self.last_error = ""

    def _load_backend(self):
        if self.backend is not None:
            return self.backend
        try:
            from plyer import tts
        except ImportError:
            self.last_error = "Text-to-speech is not available on this device."
            return None
        self.backend = tts
        return self.backend

    def speak(self, text: str, language: str = "en", rate: float = 1.0) -> bool:
        if not text.strip():
            self.last_error = "There is no lesson text to read."
            return False
        backend = self._load_backend()
        if backend is None:
            return False
        self.text = text
        self.language = language if language in {"en", "hi"} else "en"
        self.rate = min(1.25, max(0.75, float(rate)))
        self.paused = False
        speak_method = getattr(backend, "speak", None)
        if not callable(speak_method):
            self.text = ""
            self.last_error = "This device does not provide speech playback."
            return False
        kwargs = {}
        try:
            parameters = inspect.signature(speak_method).parameters
        except (TypeError, ValueError):
            parameters = {}
        if "language" in parameters:
            kwargs["language"] = self.language
        if "rate" in parameters:
            kwargs["rate"] = self.rate
        try:
            speak_method(text, **kwargs)
        except Exception as exc:
            self.text = ""
            self.last_error = f"Speech playback failed: {exc}"
            return False
        self.last_error = ""
        return True

    def pause(self) -> bool:
        if not self.text:
            self.last_error = "Start playback before pausing."
            return False
        backend = self._load_backend()
        stop_method = getattr(backend, "stop", None) if backend else None
        if not callable(stop_method):
            self.last_error = "Pause is not supported by this device."
            return False
        try:
            stop_method()
        except Exception as exc:
            self.last_error = f"Speech pause failed: {exc}"
            return False
        self.paused = True
        self.last_error = (
            "Playback paused. Resume starts this text again."
        )
        return True

    def resume(self) -> bool:
        if not self.paused:
            self.last_error = "Speech is not paused."
            return False
        return self.speak(self.text, self.language, self.rate)

    def repeat(self) -> bool:
        if not self.text:
            self.last_error = "Read some lesson text before repeating."
            return False
        return self.speak(self.text, self.language, self.rate)


_controller = SpeechController()


def speak(text: str, language: str = "en", rate: float = 1.0) -> bool:
    return _controller.speak(text, language, rate)


def pause_speaking() -> bool:
    return _controller.pause()


def resume_speaking() -> bool:
    return _controller.resume()


def repeat_speaking() -> bool:
    return _controller.repeat()


def speech_controller() -> SpeechController:
    return _controller
