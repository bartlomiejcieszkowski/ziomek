"""An instance of the Kokoro ONNX family, driven through a session written in this file.

The point of these checks is the wiring between our instance and the package: that a voice state is the
style object the package hands back and nothing copied from it, that audio and its rate come back
together, and that each voice says which instance speaks it. None of that needs weights, so no test here
opens a file or reaches the network.
"""

import numpy as np
import pytest

from ziomek.tts.engines import READY


class FakeSession:
    """The ONNX engine object, standing in for `kokoro_onnx.Kokoro` in these checks."""

    def __init__(self, style):
        self.style = style
        self.made: list[tuple[str, str]] = []

    def get_voices(self) -> list[str]:
        return ["af_heart", "am_michael"]

    def get_voice_style(self, name: str):
        self.made.append(("style", name))
        return self.style

    def create(self, text: str, voice, **kwargs):
        self.made.append(("create", text))
        return np.ones(2400, dtype=np.float32), 24000


@pytest.fixture
def a_session():
    """A session whose voice style is a thing a test can recognise by identity."""
    return FakeSession(style=object())


def an_instance(session, model: str = "kokoro-v1.0"):
    from ziomek.tts.engines.kokoro_onnx import KokoroOnnxInstance

    return KokoroOnnxInstance(model_name=model, session=session)


def test_an_instance_states_its_voices_with_itself_as_the_one_who_speaks_them(a_session):
    model = an_instance(a_session)
    model.load()

    voices = {voice.name: voice for voice in model.voices()}

    assert set(voices) == {"af_heart", "am_michael"}
    for voice in voices.values():
        assert voice.engine == "kokoro_onnx"
        assert voice.model == "kokoro-v1.0"
        assert voice.full_name.endswith("@kokoro_onnx/kokoro-v1.0")


def test_audio_spoken_through_an_instance_is_audio_alone_at_a_rate_the_instance_states(a_session):
    model = an_instance(a_session)
    model.load()

    assert model.state == READY
    assert model.sample_rate == 24000, "the rate has to be known before the first call, not after the first play"

    audio = model.speak(model.voice_state("af_heart"), "Hello there.")

    assert len(audio) == 2400, "the audio an instance answers is audio alone, not a pair with a rate"
    assert model.sample_rate == 24000, "the rate an instance states is the rate the run plays its audio at"
    assert ("create", "Hello there.") in a_session.made


def test_a_voice_state_asked_of_an_instance_is_the_style_the_package_hands_back(a_session):
    model = an_instance(a_session)
    model.load()

    assert model.voice_state("af_heart") is a_session.style, "a voice state copied on the way is not the package's own"
