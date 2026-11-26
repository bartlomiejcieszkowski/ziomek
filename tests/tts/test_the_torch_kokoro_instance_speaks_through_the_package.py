"""An instance of the torch Kokoro family, driven through a pipeline written in this file.

What these checks hold is the wiring between our instance and the torch package: a voice state is the
tensor the package handed back and nothing copied from it, audio and its rate come back together, and each
voice says which instance speaks it. None of it needs weights, so no test here reaches the network.

The rate matters here more than it looks like it should. The torch package states no sample rate at all —
its model is built for 24000 and never says so — so whoever gets audio has to be told the number by us,
and `speak` is the call that tells them.
"""

import numpy as np
import pytest

from ziomek.tts.engines import READY


class Result:
    """One thing the torch pipeline yields, holding just what we read off it."""

    def __init__(self, audio):
        self.audio = audio


class FakePipeline:
    """The torch pipeline, standing in for `kokoro.KPipeline` in these checks."""

    def __init__(self, voice_state):
        self.voice_state = voice_state
        self.asked: list[tuple[str, object]] = []

    def load_voice(self, voice):
        return self.voice_state

    def __call__(self, text, voice=None, **kwargs):
        self.asked.append((text, voice))
        yield Result(audio=np.ones(2400, dtype=np.float32))


@pytest.fixture
def a_pipeline():
    """A pipeline whose voice state is a thing a test can recognise by identity."""
    return FakePipeline(voice_state=object())


def an_instance(pipeline, voices: list[str] | None = None, model: str | None = "hexgrad/Kokoro-82M"):
    from ziomek.tts.engines.kokoro import KokoroInstance

    return KokoroInstance(model_name=model, pipeline=pipeline, voice_names=voices)


def test_audio_spoken_through_a_torch_instance_is_audio_alone_at_a_rate_the_instance_states(a_pipeline):
    model = an_instance(a_pipeline, voices=["af_heart"])
    model.load()

    assert model.state == READY

    audio = model.speak(model.voice_state("af_heart"), "Hello there.")

    assert len(audio) == 2400, "the audio an instance answers is audio alone, not a pair with a rate"
    assert model.sample_rate == 24000, (
        "the package states no rate, so an instance that does not state one cannot be played"
    )
    assert a_pipeline.asked[0][0] == "Hello there."


def test_a_voice_state_asked_of_a_torch_kokoro_instance_is_the_voice_the_package_loads(a_pipeline):
    model = an_instance(a_pipeline, voices=["af_heart"])
    model.load()

    assert model.voice_state("af_heart") is a_pipeline.voice_state, (
        "a voice state copied on the way is not the package's own"
    )


def test_an_instance_states_its_voices_with_itself_as_the_one_who_speaks_them(a_pipeline):
    model = an_instance(a_pipeline, voices=["af_heart", "am_michael"])
    model.load()

    voices = {voice.name: voice for voice in model.voices()}

    assert set(voices) == {"af_heart", "am_michael"}
    for voice in voices.values():
        assert voice.engine == "kokoro"
        assert voice.model == "hexgrad/Kokoro-82M"
        assert voice.full_name.endswith("@kokoro/hexgrad/Kokoro-82M")
