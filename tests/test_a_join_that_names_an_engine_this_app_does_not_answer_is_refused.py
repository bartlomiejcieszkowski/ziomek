"""A participant wears one voice for the whole call, so a voice name that means nothing here is refused as it is given."""

import pytest

from ziomek.roster import Roster, UnknownVoiceError


def test_a_join_naming_an_engine_this_app_does_not_answer_is_refused():
    """A voice asking another engine names nothing here, and the refusal says which engine."""
    roster = Roster()
    with pytest.raises(UnknownVoiceError) as raised:
        roster.join("Ala", voice="cosette@elevenlabs")
    assert "elevenlabs" in str(raised.value), "the refusal did not name the engine it is about"


def test_a_pool_entry_naming_an_engine_this_app_does_not_answer_is_refused_at_the_join():
    """A voice written down in the pool meets the same answer as one said at the join."""
    roster = Roster(pool=[("Ala", "cosette@elevenlabs", "plain")])
    with pytest.raises(UnknownVoiceError) as raised:
        roster.join("Ala")
    assert "elevenlabs" in str(raised.value), "the refusal did not name the engine it is about"


def test_a_join_wearing_a_name_the_call_has_never_heard_is_still_let_through():
    """A plain name is not checked against a list, so a voice this app has not seen can still be worn."""
    roster = Roster()
    assert roster.join("Ala", voice="not_a_voice").voice == "not_a_voice", "a plain name was refused"
