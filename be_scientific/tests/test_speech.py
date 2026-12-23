from bescientific.speech import SpeechController


class FakeSpeechBackend:
    def __init__(self):
        self.calls = []
        self.stopped = 0

    def speak(self, text, language="en", rate=1.0):
        self.calls.append((text, language, rate))

    def stop(self):
        self.stopped += 1


def test_speech_controller_uses_selected_language_and_bounded_speed():
    backend = FakeSpeechBackend()
    speech = SpeechController(backend)

    assert speech.speak("नमस्ते", language="hi", rate=2.0)
    assert backend.calls == [("नमस्ते", "hi", 1.25)]
    assert speech.language == "hi"
    assert speech.rate == 1.25


def test_speech_pause_resume_and_repeat_are_reported_and_replay_text():
    backend = FakeSpeechBackend()
    speech = SpeechController(backend)

    assert speech.speak("Read this.", language="en", rate=0.9)
    assert speech.pause()
    assert speech.paused
    assert backend.stopped == 1
    assert "starts this text again" in speech.last_error
    assert speech.resume()
    assert not speech.paused
    assert speech.repeat()
    assert backend.calls == [
        ("Read this.", "en", 0.9),
        ("Read this.", "en", 0.9),
        ("Read this.", "en", 0.9),
    ]


def test_speech_controller_surfaces_unavailable_backend():
    speech = SpeechController(backend=object())

    assert not speech.speak("Hello")
    assert "does not provide speech playback" in speech.last_error
    assert not speech.pause()
    assert "Start playback" in speech.last_error
