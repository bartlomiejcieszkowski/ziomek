"""What can be spoken is answered by the engine that would speak it, not by a list kept in this repo."""

from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ziomek.config import Settings
from ziomek.roster import Roster
from ziomek.server import create_app
from ziomek.tts.engines import Voice, family_named
from ziomek.tts.speech import Speech


class _Held:
    """One model a run holds, answering the voices its family states."""

    def __init__(
        self,
        engine: str = "pocket_tts",
        model: str | None = None,
        names: tuple[str, ...] = ("cosette", "marius"),
        state: str = "ready",
        detail: str = "",
    ) -> None:
        self.engine = engine
        self.model_name: str | None = model
        self.state = state
        self.detail = detail
        self.sample_rate = 24000
        self._names = list(names)

    @property
    def key(self) -> str:
        return f"{self.engine}/{self.model_name}" if self.model_name else self.engine

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def voices(self) -> list[Voice]:
        return [Voice(name=name, engine=self.engine, model=self.model_name) for name in self._names]

    def voice_state(self, voice: str) -> Any:
        raise RuntimeError("no weights were read here")

    def speak(self, state: Any, text: str) -> Any:
        raise RuntimeError("no weights were read here")

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        raise RuntimeError("no weights were read here")


@pytest.fixture
def client():
    """A page-ready app; the models it holds are put in by each test."""
    return TestClient(create_app(Settings(no_gamepad=True, no_stt=True, audio_backend="noop")))


def test_the_voices_a_family_answers_are_the_ones_its_package_states():
    """A family answers the voices its own package states, so this repo holds no copy of them."""
    family = family_named("pocket_tts")
    assert family is not None, "no family here answers to the word pocket_tts"
    with patch("pocket_tts.utils.utils._ORIGINS_OF_PREDEFINED_VOICES", {"daan": "clip", "cosette": "clip"}):
        assert family.voices() == ["cosette", "daan"], "a family answered voices other than the ones its package states"


def test_one_model_held_answers_its_voices_by_their_own_names(client):
    """While one model speaks, a voice is still named by the voice alone, as it has always been."""
    with patch("ziomek.server._speech", Speech([_Held()])):
        stated = client.get("/api/tts/voices").json()
    assert stated["voices"] == ["cosette", "marius"], "a run holding one model named its voices with more than a voice"
    assert stated["default"] == "cosette", "the name a bare voice reaches was not the voice that answers it alone"


def test_the_voice_list_a_page_reads_covers_every_model_the_run_holds(client):
    """A page reading what can be spoken is told which model speaks each name, and which one a bare name reaches."""
    held = [
        _Held(model="english_2m_refl_2026-10", names=("cosette",)),
        _Held(model="english_18m_2026-10", names=("daan",)),
    ]
    with patch("ziomek.server._speech", Speech(held)):
        stated = client.get("/api/tts/voices").json()
    assert stated["voices"] == [
        "cosette@pocket_tts/english_2m_refl_2026-10",
        "daan@pocket_tts/english_18m_2026-10",
    ], "a name was answered without the model that speaks it, or a model the run holds answered nothing"
    assert stated["default"] == "cosette@pocket_tts/english_2m_refl_2026-10", (
        "the name a bare voice reaches was not the first model the run holds"
    )
    assert [(entry["engine"], entry["model"], entry["voices"]) for entry in stated["instances"]] == [
        ("pocket_tts", "english_2m_refl_2026-10", ["cosette"]),
        ("pocket_tts", "english_18m_2026-10", ["daan"]),
    ], "a model the run holds was not stated with the voices it answers"


def test_two_families_answer_every_voice_with_the_family_that_speaks_it(client):
    """When models of two families speak, no voice is answered by a bare word that could mean either."""
    held = [
        _Held(engine="pocket_tts", model="english_2m_refl_2026-10", names=("cosette",)),
        _Held(engine="kokoro_onnx", names=("af_heart", "am_michael")),
    ]
    with patch("ziomek.server._speech", Speech(held)):
        stated = client.get("/api/tts/voices").json()

    assert stated["voices"] == [
        "cosette@pocket_tts/english_2m_refl_2026-10",
        "af_heart@kokoro_onnx",
        "am_michael@kokoro_onnx",
    ], "a voice answered by one of two families was written so the other family could be meant"
    assert stated["default"] == "cosette@pocket_tts/english_2m_refl_2026-10", (
        "the name a bare voice reaches was not the first model the run holds"
    )


def test_a_model_that_cannot_be_spoken_with_is_stated_with_the_reason(client):
    """A model that can never speak here is read as what it is, rather than as an empty list of voices."""
    held = [_Held(engine="kokoro", names=(), state="not_installed", detail="kokoro is not installed here")]
    with patch("ziomek.server._speech", Speech(held)):
        stated = client.get("/api/tts/voices").json()
    entry = stated["instances"][0]
    assert (entry["engine"], entry["state"], entry["detail"]) == (
        "kokoro",
        "not_installed",
        "kokoro is not installed here",
    ), "a model that cannot speak here did not state which kind of not-it-cannot this is"
    assert stated["voices"] == [], "a model that cannot speak here answered voices it does not have"


def test_the_roster_draws_only_voices_the_run_can_speak():
    """A voice given to a participant has to be one this run can actually speak with."""
    roster = Roster(speech=Speech([_Held(names=("daan",))]))
    assert roster.join("Ala").voice == "daan", "a participant was given a voice this run cannot speak"
