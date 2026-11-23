"""A voice can name the model it wants spoken with, and the run answers by that model or says why not."""

import pytest

from ziomek.tts.engines import READY
from ziomek.tts.speech import Speech


def a_model(engine="pocket_tts", model=None, voices=()):
    """A model a run holds, which remembers what it was asked to speak."""

    class Held:
        def __init__(self):
            self.engine = engine
            self.model_name = model
            self.key = engine if model is None else f"{engine}/{model}"
            self.state = READY
            self.detail = ""
            self.sample_rate = 24000
            self.spoken = []

        @property
        def ready(self):
            return self.state == READY

        def load(self, model=None, model_path=None):
            self.state = READY

        def voices(self):
            return list(voices)

        def voice_state(self, voice):
            return {}

        def speak(self, state, text):
            self.spoken.append(text)
            return None

    return Held()


def test_a_voice_naming_a_model_this_run_holds_is_answered_by_that_model():
    """A voice stating which model it wants is not answered by a different model of the same family."""
    small = a_model(model="english_2m_refl_2026-10")
    big = a_model(model="english_18m_2026-10")
    speech = Speech([small, big])

    spoken_with, name = speech.find("cosette@pocket_tts/english_18m_2026-10")

    assert spoken_with is big
    assert name == "cosette"


def test_a_voice_naming_no_model_is_answered_by_the_first_model_that_can_speak():
    """A voice that states nothing still has to be spoken by something, and one model answers it."""
    first = a_model(model="english_2m_refl_2026-10")
    second = a_model(model="english_18m_2026-10")
    speech = Speech([first, second])

    spoken_with, name = speech.find("cosette")

    assert spoken_with is first
    assert name == "cosette"


def test_a_voice_naming_a_model_this_run_does_not_hold_is_refused_with_the_reason():
    """Speaking a voice with a model that was not asked for is not done quietly."""
    held = a_model(model="english_2m_refl_2026-10")
    speech = Speech([held])

    with pytest.raises(ValueError, match="english_18m_2026-10"):
        speech.find("cosette@pocket_tts/english_18m_2026-10")


def test_a_voice_naming_an_engine_nothing_here_answers_is_refused_with_the_reason():
    """A voice asking for an engine this app does not answer cannot be spoken by any model here."""
    held = a_model()
    speech = Speech([held])

    with pytest.raises(ValueError, match="elevenlabs"):
        speech.find("cosette@elevenlabs")


def test_a_voice_naming_an_engine_that_is_here_is_answered_by_a_model_of_that_engine():
    """An engine stated without a model is answered by any model of that engine the run can speak with."""
    pocket = a_model(engine="pocket_tts", model="english_2m_refl_2026-10")
    speech = Speech([pocket])

    spoken_with, _ = speech.find("cosette@pocket_tts")

    assert spoken_with is pocket


def test_the_cache_handed_to_a_model_is_that_models_own():
    """What a model needs in hand to speak a voice is its own shape, never another model's."""
    first = a_model(model="english_2m_refl_2026-10")
    second = a_model(model="english_18m_2026-10")
    speech = Speech([first, second])

    assert speech.cache_of(first) is not speech.cache_of(second)
    assert speech.cache_of(first) is speech.cache_of(first)
