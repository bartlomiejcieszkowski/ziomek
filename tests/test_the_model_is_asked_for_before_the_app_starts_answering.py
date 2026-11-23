"""The app is asked to speak before it starts answering, so no say is the first to wait for a model."""

from unittest.mock import MagicMock, patch

from ziomek.config import Settings
from ziomek.server import run_server
from ziomek.tts.engines import Voice
from ziomek.tts.speech import Speech


class _ModelThatCannotComeUp:
    """A model that was made but whose weights refuse to be read, so it never speaks."""

    engine = "pocket_tts"
    model_name: str | None = "english"
    key = "pocket_tts/english"
    sample_rate = 24000
    state = "loading"
    detail = ""

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def voices(self) -> list[Voice]:
        return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        raise RuntimeError("no model here")

    def voice_state(self, voice: str):
        raise RuntimeError("no model here")

    def speak(self, state, text: str):
        raise RuntimeError("no model here")


def started_with(settings, held, **flags):
    """Start a run whose models and server are stand-ins, and return what each was asked for, in order."""
    asked = []
    if held is None:
        held = MagicMock()
        held.bring_up.side_effect = lambda **kwargs: asked.append(("models", kwargs))
    with (
        patch("ziomek.server._speech", held),
        patch("ziomek.server.Settings.compose", return_value=settings),
        patch("ziomek.server.create_app"),
        patch("ziomek.server.setup_logging"),
        patch("ziomek.server.uvicorn.run", side_effect=lambda *args, **kwargs: asked.append(("serving", None))),
    ):
        run_server(**flags)
    return asked


def test_the_models_are_brought_up_before_the_app_starts_answering():
    """Nothing can be said to the app before the models it will speak with were brought up."""
    asked = started_with(Settings(no_gamepad=True, no_stt=True), None)
    assert [what for what, _ in asked] == ["models", "serving"], "the app answered before it could speak"


def test_the_path_named_in_config_is_handed_to_the_models_being_brought_up():
    """A custom weights file chosen in config is what the start-up ask names."""
    settings = Settings(no_gamepad=True, no_stt=True, model_path="C:/weights/custom.yaml")
    asked = started_with(settings, None)
    what_was_asked, named = asked[0]
    assert what_was_asked == "models", "something was answered before the models were brought up"
    assert named["model_path"] == "C:/weights/custom.yaml", "a model other than the one config named was brought up"


def test_the_app_still_starts_answering_when_a_model_cannot_be_brought_up():
    """A model that fails to come up is a problem stated, not an app that never answers."""
    held = _ModelThatCannotComeUp()
    asked = started_with(Settings(no_gamepad=True, no_stt=True), Speech([held]))
    assert held.state == "failed", "a model that could not come up did not say so in its state"
    assert [what for what, _ in asked] == ["serving"], "the app refused to answer because a model would not come up"
