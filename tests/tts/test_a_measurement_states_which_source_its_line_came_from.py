"""A measurement says which words and from where, so a figure can be traced."""

import csv
import logging
from pathlib import Path
from typing import Any

import pytest

from ziomek.tts.accuracy import _run_accuracy, main


class _Heard:
    text = ""


class _ModelThatSpeaks:
    """A speech model that answers every call an instance is asked to answer."""

    engine = "pocket_tts"
    sample_rate = 24000
    state = "ready"
    detail = ""

    def __init__(self) -> None:
        self.model_name: str | None = "english"
        self.key = "pocket_tts/english"

    @property
    def ready(self) -> bool:
        return True

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        pass

    def voices(self) -> list:
        return []

    def voice_state(self, voice: str) -> dict:
        return {}

    def speak(self, state: dict, text: str) -> Any:
        # A short burst of silence, so a row is written and the audio is not the thing under test.
        return [0.0] * 240


class _Listener:
    """A listener that hears nothing, so a transcription is never the thing under test."""

    def start_from_file(self, *args, **kwargs) -> None:
        pass

    def reconfigure(self, *args, **kwargs) -> None:
        pass

    def transcribe_chunk(self, audio: Any, sample_rate: int) -> Any:
        return _Heard()

    def shutdown(self) -> None:
        pass


class _VoiceCache:
    def load_voice(self, voice: str) -> dict:
        return {}


class _RunHoldingModel:
    def __init__(self, instances: list) -> None:
        self.instances = instances
        self.cache_dir = None
        self._cache = _VoiceCache()

    @property
    def ready(self) -> bool:
        return True

    def bring_up(self, model_path: str | None = None) -> list[str]:
        return []

    def cache_of(self, instance: Any) -> Any:
        return self._cache


@pytest.fixture
def spoken(tmp_path, monkeypatch):
    """Write one measurement table through a model that is not real."""

    def run(*, categories: list[str], **flags) -> str:
        csv_path = tmp_path / "figures.csv"
        monkeypatch.setattr(
            "ziomek.tts.accuracy.build_speech", lambda **kwargs: (_RunHoldingModel([_ModelThatSpeaks()]), [])
        )
        monkeypatch.setattr("ziomek.stt.STTEngine", lambda *args, **kwargs: _Listener())
        monkeypatch.setattr(logging.Logger, "warning", lambda *args, **kwargs: None)
        monkeypatch.setattr(logging.Logger, "error", lambda *args, **kwargs: None)
        main(voices=["cosette"], stt_models=["base"], categories=categories, output=str(csv_path), **flags)
        return Path(csv_path).read_text(encoding="utf-8-sig")

    return run


def test_a_measurement_row_states_the_source_of_the_line_it_spoke():
    """A figure is worthless if a person cannot tell which words it was measured over."""
    results = _run_accuracy(
        _ModelThatSpeaks(),
        _VoiceCache(),
        _Listener(),
        "cosette",
        "base",
        [("long", "It was thus that she opened her prison.", "E. M. Forster, The Machine Stops")],
        1,
    )
    assert results[0]["source"] == "E. M. Forster, The Machine Stops"


def test_a_line_that_states_no_source_is_stated_as_such():
    """A line written here should not read as if it came from somewhere else."""
    results = _run_accuracy(
        _ModelThatSpeaks(), _VoiceCache(), _Listener(), "cosette", "base", [("long", "Some words.", "")], 1
    )
    assert results[0]["source"] == ""


def test_the_table_written_by_a_measurement_carries_the_source_of_each_line(spoken, tmp_path):
    """A downloaded table must state where its figures came from, not the program's memory of it."""
    spoken(categories=["long"])
    with open(tmp_path / "figures.csv", newline="", encoding="utf-8-sig") as written:
        rows = list(csv.DictReader(written))
    assert rows, "a measurement was written with nothing in it"
    stated = {row["source"] for row in rows}
    assert any("Project Gutenberg ebook 72890" in source for source in stated), (
        f"no row said where its words came from: {stated}"
    )
