"""The app is asked to speak before it starts answering, so no say is the first to wait for a model."""

from unittest.mock import patch

from ziomek.config import Settings
from ziomek.server import run_server


def started_with(settings, **flags):
    """Start a run whose model and server are stand-ins, and return what each was asked for, in order."""
    asked = []
    model = patch("ziomek.server._tts_model").start()
    model.load.side_effect = lambda **kwargs: asked.append(("model", kwargs))
    try:
        with (
            patch("ziomek.server.Settings.compose", return_value=settings),
            patch("ziomek.server.create_app"),
            patch("ziomek.server.setup_logging"),
            patch("ziomek.server.uvicorn.run", side_effect=lambda *args, **kwargs: asked.append(("serving", None))),
        ):
            run_server(**flags)
    finally:
        patch.stopall()
    return asked


def test_the_model_is_asked_for_before_the_app_starts_answering():
    """Nothing can be said to the app before its model was asked for."""
    settings = Settings(no_gamepad=True, no_stt=True)
    asked = started_with(settings)
    assert [what for what, _ in asked] == ["model", "serving"], "the app answered before it could speak"


def test_the_model_named_in_config_is_the_one_asked_for_before_answering():
    """The word chosen in config is what the startup ask names."""
    settings = Settings(no_gamepad=True, no_stt=True, tts_model="english_7m_2026-10")
    asked = started_with(settings)
    what_was_asked, named = asked[0]
    assert what_was_asked == "model", "something was answered before the model was asked for"
    assert named["tts_model"] == "english_7m_2026-10", "a model other than the named one was asked for"


def test_the_app_still_starts_answering_when_the_voice_could_not_be_loaded():
    """A voice that cannot be loaded is a problem stated, not an app that never comes up."""
    settings = Settings(no_gamepad=True, no_stt=True)
    asked = []
    model = patch("ziomek.server._tts_model").start()
    model.load.side_effect = RuntimeError("no model here")
    try:
        with (
            patch("ziomek.server.Settings.compose", return_value=settings),
            patch("ziomek.server.create_app"),
            patch("ziomek.server.setup_logging"),
            patch("ziomek.server.uvicorn.run", side_effect=lambda *args, **kwargs: asked.append("serving")),
        ):
            run_server()
    finally:
        patch.stopall()
    assert model.load.called, "nothing asked for the voice, so nothing could fail"
    assert asked == ["serving"], "the app refused to answer because of a voice it could not load"
