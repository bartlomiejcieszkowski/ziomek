"""A voice can name the model it wants spoken with; a run that asked for another still speaks it and says so."""

import logging
from unittest.mock import MagicMock

import pytest

from ziomek.tts.engine import TTSModelWrapper
from ziomek.tts.voice import VoiceStateCache


def a_model_the_run_loaded(loaded_model_name):
    """A stand-in for the engine, remembering each name a voice state was asked for."""
    model = MagicMock(spec=TTSModelWrapper)
    model.loaded_model_name = loaded_model_name
    model.model.get_state_for_audio_prompt.return_value = {"voice": "cosette"}
    return model


def test_a_voice_written_with_its_engine_is_asked_of_the_engine_by_its_voice_name():
    """The engine knows voices by name alone, so the parts written after `@` are not asked of it."""
    model = a_model_the_run_loaded(None)
    VoiceStateCache(model).load_voice("cosette@pocket_tts/english_2m_2026-10")
    model.model.get_state_for_audio_prompt.assert_called_once_with("cosette")


def test_a_voice_naming_a_model_this_run_did_not_ask_for_is_still_spoken():
    """A wish is not a refusal: the voice is answered with a state from the model that is loaded."""
    model = a_model_the_run_loaded("english")
    state = VoiceStateCache(model).load_voice("cosette@pocket_tts/english_2m_2026-10")
    assert state == {"voice": "cosette"}, "a voice naming another model was not spoken at all"


def test_a_voice_naming_a_model_this_run_did_not_ask_for_says_which_model_it_is_spoken_with(caplog):
    """What the caller will hear is not what its name asks for, so the difference is reported."""
    caplog.set_level(logging.WARNING)
    model = a_model_the_run_loaded("english")
    VoiceStateCache(model).load_voice("cosette@pocket_tts/english_2m_2026-10")
    reported = " ".join(record.message for record in caplog.records if record.levelno >= logging.WARNING)
    assert "english_2m_2026-10" in reported and "english" in reported, (
        "the report did not state both the model the voice asked for and the one it was spoken with"
    )


def test_a_voice_naming_the_model_this_run_was_asked_for_says_nothing_about_it(caplog):
    """A voice asking for what is loaded is not worth a report."""
    caplog.set_level(logging.WARNING)
    model = a_model_the_run_loaded("english_2m_2026-10")
    VoiceStateCache(model).load_voice("cosette@pocket_tts/english_2m_2026-10")
    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_a_voice_naming_an_engine_this_app_does_not_answer_is_not_asked_of_the_engine():
    """A voice meant for another engine is not passed to this one under a shortened name."""
    model = a_model_the_run_loaded(None)
    with pytest.raises(ValueError):
        VoiceStateCache(model).load_voice("cosette@elevenlabs/english")
    model.model.get_state_for_audio_prompt.assert_not_called()
