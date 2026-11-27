"""A measurement kept in the store says which speech model made the audio it measured.

Two speech models can be measured in one run, and comparing them is the reason to. A run kept in the
store has to say which models made the audio, or a figure read back later belongs to nothing: the numbers
for two models would sit in one list with nothing telling them apart.
"""

import logging
from unittest.mock import patch

import numpy as np

import ziomek.tts.accuracy as accuracy
from ziomek.benchmark.store import list_runs


class _ModelThatSpeaks:
    """A speech model answering audio without reading weights, so no model is reached here."""

    def __init__(self, model_name: str, engine: str = "pocket_tts") -> None:
        self.engine: str = engine
        self.model_name: str | None = model_name
        self.state: str = "ready"
        self.detail: str = ""
        self.sample_rate: int = 24000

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
        # A quarter second of near-silence: enough for a row to be measured without real audio.
        return np.full(6000, 0.001, dtype=np.float32)

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        return None


class _RunHoldingModels:
    """The models a measurement was asked for, in the order they were named."""

    def __init__(self, models: list[_ModelThatSpeaks]) -> None:
        self.instances: list[_ModelThatSpeaks] = models
        self.caches: dict[str, object] = {}

    @property
    def ready(self) -> bool:
        return any(instance.ready for instance in self.instances)

    @property
    def cache_dir(self) -> str:
        return ""

    def bring_up(self, model_path: str | None = None) -> list[str]:
        return []

    def cache_of(self, instance):
        class _States:
            def __init__(self, through: _ModelThatSpeaks) -> None:
                self.through = through

            def load_voice(self, voice: str):
                return self.through.voice_state(voice)

        return self.caches.setdefault(instance.key, _States(instance))

    def voices(self) -> list[str]:
        return []


class _Listener:
    """A listener which answers known words, so a transcription needs no model here."""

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


def _measure_through(tmp_path, models: list[_ModelThatSpeaks], named: list[str]):
    """Measure one voice through the models named, keeping the run in a store of its own."""
    held = _RunHoldingModels(models)
    store = tmp_path / "store"

    with (
        patch("ziomek.tts.accuracy.build_speech", return_value=(held, [])),
        patch("ziomek.stt.STTEngine", _Listener),
        patch.object(logging.Logger, "warning", lambda *a, **k: None),
        patch.object(logging.Logger, "error", lambda *a, **k: None),
    ):
        rows = accuracy.main(
            voices=["cosette"],
            stt_models=["tiny"],
            categories=["simple"],
            iterations=1,
            tts_models=named,
            output=str(tmp_path / "measured.csv"),
            output_dir=str(tmp_path / "wavs"),
            store=True,
            store_dir=str(store),
        )
    return rows, store


def test_a_stored_measurement_names_the_speech_models_it_measured(tmp_path):
    """The kept run states the speech models the measurement spoke through."""
    named = ["english_2m_refl_2026-10", "kokoro_onnx/kokoro-v1.0"]
    rows, store = _measure_through(
        tmp_path,
        [_ModelThatSpeaks("english_2m_refl_2026-10"), _ModelThatSpeaks("kokoro-v1.0", engine="kokoro_onnx")],
        named,
    )
    assert rows, "a measurement asked for two speech models and measured neither"

    kept = list_runs(store_dir=str(store))
    assert len(kept) == 1, f"a measurement kept one run and the store answered {len(kept)}"
    assert set(kept[0].tts_models) == {"pocket_tts/english_2m_refl_2026-10", "kokoro_onnx/kokoro-v1.0"}, (
        "a measurement through two speech models kept a run which names no speech model, so the figures "
        "read back cannot be put against either model"
    )


def test_a_stored_row_says_which_speech_model_made_the_audio_it_measured(tmp_path):
    """A row read back from the store can be traced to the model that spoke it."""
    named = ["english_2m_refl_2026-10", "kokoro_onnx/kokoro-v1.0"]
    _measure_through(
        tmp_path,
        [_ModelThatSpeaks("english_2m_refl_2026-10"), _ModelThatSpeaks("kokoro-v1.0", engine="kokoro_onnx")],
        named,
    )

    kept = list_runs(store_dir=str(tmp_path / "store"))
    assert kept, "a measurement was kept and nothing came back from the store"
    made = {(row.get("tts_model"), row.get("voice")) for row in kept[0].results}
    asked_for = {
        ("pocket_tts/english_2m_refl_2026-10", "cosette"),
        ("kokoro_onnx/kokoro-v1.0", "cosette"),
    }
    assert made == asked_for, (
        "a stored row states neither which speech model nor which voice made the audio, so a figure taken "
        f"out of the store cannot be traced to what it measured; the rows answer {sorted(map(str, made))}"
    )
