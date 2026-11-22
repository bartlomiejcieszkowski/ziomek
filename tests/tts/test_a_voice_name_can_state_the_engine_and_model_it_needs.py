"""A voice can state the engine that speaks it and the model it needs, written `voice@engine/model`."""

import pytest

from ziomek.tts.voices import voice_parts


def test_a_voice_named_by_itself_alone_leaves_engine_and_model_to_the_run():
    """An old name still reads, so a call written before this spelling keeps its voices."""
    assert voice_parts("cosette") == ("cosette", None, None), "a name written without an engine no longer reads"


def test_a_voice_named_with_its_engine_leaves_the_model_to_what_the_run_was_asked_for():
    """Naming the engine alone asks that engine for whatever model it was told to speak with."""
    assert voice_parts("cosette@pocket_tts") == ("cosette", "pocket_tts", None), "the named engine was not answered"


def test_a_voice_named_with_a_model_states_that_model():
    """The part after the slash states the model the voice must be spoken with."""
    assert voice_parts("cosette@pocket_tts/english_2m_2026-10") == (
        "cosette",
        "pocket_tts",
        "english_2m_2026-10",
    ), "the model a voice named was not answered"


def test_a_voice_naming_an_engine_this_app_does_not_answer_is_not_read_as_a_voice():
    """A name asking another engine names nothing here, and the refusal states which engine."""
    with pytest.raises(ValueError) as raised:
        voice_parts("cosette@elevenlabs/english")
    assert "elevenlabs" in str(raised.value), "the refusal did not name the engine it is about"
