"""A participant wears one voice for the whole call, so a voice name that means nothing here is refused as it is given."""

import pytest

from ziomek.roster import Roster, UnknownVoiceError
from ziomek.tts.engines import Voice
from ziomek.tts.speech import Speech


class _OneModel:
    """One model a run holds, answering the voices it is told it has."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.engine = "pocket_tts"
        self.model_name: str | None = None
        self.state = "ready"
        self.detail = ""
        self.sample_rate = 24000
        self._names = list(names)

    @property
    def key(self) -> str:
        return self.engine

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def voices(self) -> list[Voice]:
        return [Voice(name=name, engine=self.engine, model=self.model_name) for name in self._names]

    def voice_state(self, voice: str):
        raise RuntimeError("no weights were read here")

    def speak(self, state, text: str):
        raise RuntimeError("no weights were read here")

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        raise RuntimeError("no weights were read here")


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


def test_a_join_naming_a_model_this_run_does_not_hold_is_refused():
    """A voice that says which model should speak it is answered by a run holding that model."""
    roster = Roster(speech=Speech([_OneModel(("daan",))]))
    with pytest.raises(UnknownVoiceError) as raised:
        roster.join("Ala", voice="cosette@pocket_tts/english_18m_2026-10")
    assert "english_18m_2026-10" in str(raised.value), "the refusal did not name the model it is about"


def test_a_join_wearing_a_plain_name_is_left_to_the_model_even_when_a_run_is_held():
    """A voice written on its own is answered by the model itself, which can speak a name no list here mentions."""
    roster = Roster(speech=Speech([_OneModel(("daan",))]))
    assert roster.join("Ala", voice="evelyn").voice == "evelyn", (
        "a plain name was refused although a model could still answer it"
    )


def test_a_join_wearing_a_name_the_call_has_never_heard_is_still_let_through():
    """A plain name is not checked against a list, so a voice this app has not seen can still be worn."""
    roster = Roster()
    assert roster.join("Ala", voice="not_a_voice").voice == "not_a_voice", "a plain name was refused"
