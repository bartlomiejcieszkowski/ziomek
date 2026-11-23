"""A voice can name the model it wants spoken with; a run that asked for another still speaks it and says so."""

import logging
from unittest.mock import MagicMock

import pytest

from ziomek.tts.engines.pocket_tts import PocketTTSInstance
from ziomek.tts.voice import VoiceStateCache


def a_model_the_run_loaded(model_name):
    """A stand-in for the model a run holds, remembering each name a voice state was asked for."""
    model = MagicMock(spec=PocketTTSInstance)
    model.model_name = model_name
    model.voice_state.return_value = {"voice": "cosette"}
    return model


def test_the_model_a_run_holds_is_asked_with_the_voice_name_as_it_was_written():
    """The name is not shortened on the way to the model that speaks: it decides what a name means."""
    model = a_model_the_run_loaded(None)
    VoiceStateCache(model).load_voice("cosette@pocket_tts/english_2m_2026-10")
    model.voice_state.assert_called_once_with("cosette@pocket_tts/english_2m_2026-10")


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
    model.voice_state.assert_not_called()
