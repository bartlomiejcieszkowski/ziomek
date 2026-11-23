"""A voice measured through more than one speech model answers one set of rows for each model.

The same words spoken by two models of the same voice are compared to find the model that hears
best, which is why the two are measured in one run: the words, the voice and the listener stay
identical and only the speech model changes.
"""

import csv
import logging
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

import ziomek.tts.accuracy as accuracy


class _ModelThatSpeaks:
    """A speech model which answers audio without reading weights, so no model is reached here."""

    def __init__(self, model_name: str | None, state: str = "ready", detail: str = "") -> None:
        self.engine: str = "pocket_tts"
        self.model_name: str | None = model_name
        self.state: str = state
        self.detail: str = detail
        self.sample_rate: int = 24000
        self.spoken_through_me: list[str] = []

    @property
    def key(self) -> str:
        return self.engine if self.model_name is None else f"{self.engine}/{self.model_name}"

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def voices(self) -> list:
        from ziomek.tts.engines import Voice

        return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

    def voice_state(self, voice: str):
        return f"state of {voice}"

    def speak(self, state, text: str):
        self.spoken_through_me.append(text)
        # A quarter second of near-silence, which is enough for the measured rows without audio.
        return np.full(6000, 0.001, dtype=np.float32)

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        if self.state != "ready":
            raise RuntimeError(self.detail or "no weights were read here")


class _RunHoldingModels:
    """The models a benchmark was asked for, in the order they were named."""

    def __init__(self, models: list[_ModelThatSpeaks]) -> None:
        self.instances: list[_ModelThatSpeaks] = models
        self.caches: dict[str, object] = {}
        self.asked_for: list[str] | None = None

    @property
    def ready(self) -> bool:
        return any(instance.ready for instance in self.instances)

    @property
    def cache_dir(self) -> str:
        return ""

    def bring_up(self, model_path: str | None = None) -> list[str]:
        problems: list[str] = []
        for instance in self.instances:
            if instance.ready:
                continue
            instance.state = "failed"
            problems.append(f"{instance.key} could not be loaded")
        return problems

    def cache_of(self, instance):
        """The voice states for one model, answered as the run answers them."""

        class _States:
            def __init__(self, through: _ModelThatSpeaks) -> None:
                self.through = through

            def load_voice(self, voice: str):
                return self.through.voice_state(voice)

        return self.caches.setdefault(instance.key, _States(instance))

    def voices(self) -> list[str]:
        return []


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
def measured(tmp_path):
    """Measure one voice through the models named, answering the rows and the files written."""

    def measure(models: list[_ModelThatSpeaks], tts_models: list[str], **flags):
        held = _RunHoldingModels(models)
        csv_path = tmp_path / "measured.csv"
        wav_dir = tmp_path / "wavs"
        with (
            patch("ziomek.tts.accuracy.build_speech", return_value=(held, [])) as built,
            patch("ziomek.stt.STTEngine", _Listener),
            patch.object(logging.Logger, "warning", lambda *a, **k: None),
            patch.object(logging.Logger, "error", lambda *a, **k: None),
        ):
            rows = accuracy.main(
                voices=["cosette"],
                stt_models=["base"],
                categories=["simple"],
                iterations=1,
                tts_models=tts_models,
                output=str(csv_path),
                output_dir=str(wav_dir),
                **flags,
            )
        return rows, csv_path, wav_dir, held, built

    return measure


def test_the_same_voice_measured_through_two_models_answers_rows_for_each_measured(measured):
    first = _ModelThatSpeaks("english")
    second = _ModelThatSpeaks("english_18m_2026-10")

    rows, _, _, _, _ = measured([first, second], ["english", "english_18m_2026-10"])

    assert {row["tts_model"] for row in rows} == {"pocket_tts/english", "pocket_tts/english_18m_2026-10"}


def test_the_model_measured_for_a_row_is_written_in_the_report(measured):
    first = _ModelThatSpeaks("english")
    second = _ModelThatSpeaks("english_18m_2026-10")

    _, csv_path, _, _, _ = measured([first, second], ["english", "english_18m_2026-10"])

    with open(csv_path) as f:
        written = sorted({row["tts_model"] for row in csv.DictReader(f)})

    assert written == ["pocket_tts/english", "pocket_tts/english_18m_2026-10"]


def test_a_model_that_was_measured_through_wrote_a_file_for_the_words_it_spoke(measured):
    first = _ModelThatSpeaks("english")
    second = _ModelThatSpeaks("english_18m_2026-10")

    rows, _, wav_dir, _, _ = measured([first, second], ["english", "english_18m_2026-10"])

    wrote = {}
    for key in ("pocket_tts/english", "pocket_tts/english_18m_2026-10"):
        files = [row for row in rows if row["tts_model"] == key]
        assert files, f"nothing was measured through {key}"
        wrote[key] = {wav_dir / Path(row["wav"]).name for row in files}
        assert all(path.exists() for path in wrote[key]), f"the report names a file {key} never wrote"

    assert wrote["pocket_tts/english"].isdisjoint(wrote["pocket_tts/english_18m_2026-10"]), (
        "the two models wrote over one another's files"
    )


def test_a_model_which_could_not_be_spoken_with_is_stated_rather_than_left_out(measured):
    first = _ModelThatSpeaks("english")
    absent = _ModelThatSpeaks("english_24l_2026-10", state="failed", detail="no weights here")

    rows, _, _, _, _ = measured([first, absent], ["english", "english_24l_2026-10"])

    stated = {row["tts_model"]: row["spoke"] for row in rows if row["tts_model"] == "pocket_tts/english_24l_2026-10"}
    assert stated == {"pocket_tts/english_24l_2026-10": False}
    assert first.spoken_through_me, "the model which can speak was not measured while another failed"


def test_the_models_asked_of_the_run_are_the_ones_named_for_a_benchmark(measured):
    first = _ModelThatSpeaks("english")

    _, _, _, _, built = measured([first], ["english"])

    assert built.call_args.kwargs["models"] == ["english"]
    assert built.call_args.kwargs["allow_several"] is True


def _measured_through(tts_model: str, levenshtein: float, wer: float) -> dict:
    """One row as the measurement answers it, for one speech model."""
    return {
        "voice": "cosette",
        "tts_model": tts_model,
        "spoke": True,
        "wav": "",
        "stt_model": "base",
        "category": "simple",
        "text": "hello world",
        "transcribed": "hello world",
        "iteration": 1,
        "duration_s": 0.01,
        "gen_time_ms": 10.0,
        "levenshtein": levenshtein,
        "wer": wer,
    }


def test_two_speech_models_measured_are_not_blended_into_one_figure(capsys):
    """Two speech models answering one voice keep their figures apart, so a person can tell them apart."""
    rows = [
        _measured_through("pocket_tts/english_2m_refl_2026-10", levenshtein=1.0, wer=0.0),
        _measured_through("pocket_tts/english_7m_2026-10", levenshtein=0.5, wer=0.5),
    ]

    accuracy._print_summary(rows)
    printed = capsys.readouterr().out

    for key in ("pocket_tts/english_2m_refl_2026-10", "pocket_tts/english_7m_2026-10"):
        assert any(key in line and line.strip().endswith(":") for line in printed.splitlines()), (
            f"nothing was stated as the figures for {key}"
        )
    assert "lev=1.0000" in printed, "the model which was heard exactly is not stated as such"
    assert "lev=0.5000" in printed, "the model which was heard wrongly is not stated as such"
    assert "lev=0.7500" not in printed, "the two models were blended into one figure"
