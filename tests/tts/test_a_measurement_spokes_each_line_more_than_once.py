"""A measurement should repeat each line, because one take of one sentence is noisy.

One sample was measured to move by 0.0651 of a Levenshtein score between two runs of the same
model over the same sentence, which is more than the difference between two Pocket TTS models.
"""

import logging
from unittest.mock import patch

import pytest

import ziomek.tts.accuracy as accuracy


class _ModelThatSpeaks:
    """A model which says how many times it was asked to speak each line."""

    def __init__(self, model_name: str = "english") -> None:
        self.engine: str = "pocket_tts"
        self.model_name: str | None = model_name
        self.key: str = f"pocket_tts/{model_name}"
        self.sample_rate: int = 24000
        self.state: str = "ready"
        self.spoken_texts: list[str] = []

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        pass

    def voices(self) -> list:
        from ziomek.tts.engines import Voice

        return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

    def voice_state(self, voice: str):
        return {"voice": voice}

    def speak(self, state, text: str):
        self.spoken_texts.append(text)
        return [0.0] * 4800


class _Cache:
    def load_voice(self, voice: str):
        return {"voice": voice}


class _RunHoldingModel:
    def __init__(self, instance: _ModelThatSpeaks) -> None:
        self.instances: list[_ModelThatSpeaks] = [instance]

    def bring_up(self, model_path: str | None = None) -> list[str]:
        return []

    def cache_of(self, instance) -> _Cache:
        return _Cache()


class _Listener:
    """A listener which answers the words it was given, so a transcription is known without a model."""

    def start_from_file(self) -> None:
        pass

    def reconfigure(self, engine: str, model: str) -> None:
        pass

    def transcribe_chunk(self, audio, sample_rate: int):
        class _Answer:
            text = "hello world"

        return _Answer()

    def shutdown(self) -> None:
        pass


@pytest.fixture
def spoken(tmp_path):
    """Speak one line through one model with the flags given, answering the rows and the asks."""

    def measure(**flags):
        model = _ModelThatSpeaks()
        csv_path = tmp_path / "measured.csv"
        with (
            patch("ziomek.tts.accuracy.build_speech", return_value=(_RunHoldingModel(model), [])),
            patch("ziomek.stt.STTEngine", _Listener),
            patch.object(logging.Logger, "warning", lambda *a, **k: None),
            patch.object(logging.Logger, "error", lambda *a, **k: None),
        ):
            rows = accuracy.main(
                voices=["cosette"],
                stt_models=["base"],
                categories=["simple"],
                output=str(csv_path),
                **flags,
            )
        return rows, model

    return measure


def test_a_measurement_spokes_each_line_more_than_once_when_nothing_was_stated(spoken):
    """One take of one sentence is not a measurement; a run named nothing still repeats each line."""
    rows, model = spoken()

    assert len(model.spoken_texts) > 1, "one sentence was spoken once and called a measurement"
    assert len(rows) > 1, "one sentence was measured once and called a result"


def test_the_number_of_times_each_line_is_spoken_is_the_number_stated(spoken):
    """The number of samples stays something a person can set."""
    rows, model = spoken(iterations=2)

    assert len(model.spoken_texts) == 2, "the stated number of samples was not what was spoken"
    assert len(rows) == 2
