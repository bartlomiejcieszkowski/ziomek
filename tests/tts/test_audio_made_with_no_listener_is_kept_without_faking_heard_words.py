"""Audio made while nobody could hear it is kept, and does not pretend to have been heard.

The accuracy tool logs that it is "running TTS-only mode" when its listener never came up, and then asked a
missing listener for words anyway, so every voice died with `'NoneType' object has no attribute
'transcribe_chunk'`. The audio was already written by then. What that mode can honestly do is make the audio,
keep it, and say that no words were compared -- rather than fail one voice at a time over a thing it already
knows.
"""

from pathlib import Path

import numpy as np

from ziomek.tts.accuracy import _run_accuracy


class _ASpokenModel:
    """A speech model ready to speak, with no weights behind it: answers a fixed stretch of audio."""

    def __init__(self) -> None:
        self.engine = "pocket_tts"
        self.model_name = "english_2m_refl_2026-10"
        self.state = "ready"
        self.detail = ""
        self.key = "pocket_tts/english_2m_refl_2026-10"
        self.sample_rate = 24000
        # Declared as the protocol declares it: an instance asked for a family alone names no model.
        self.model_name: str | None = "english_2m_refl_2026-10"

    @property
    def ready(self) -> bool:
        return True

    def voices(self) -> list:
        return ["cosette"]

    def voice_state(self, voice: str):
        return object()

    def load(self, model=None, model_path=None) -> None:
        self.state = "ready"

    def speak(self, state, text: str):
        return np.ones(24000, dtype=np.float32)


class _AVoiceCache:
    """Holds a voice in memory so the cost of loading it is not read as the cost of speaking."""

    def load_voice(self, voice: str):
        return object()


def test_audio_made_with_no_listener_is_kept_without_faking_heard_words(tmp_path: Path) -> None:
    rows = _run_accuracy(
        _ASpokenModel(),
        _AVoiceCache(),
        None,
        "cosette",
        "tiny",
        [("simple", "The machine stops.", "a source")],
        1,
        output_dir=str(tmp_path),
    )

    assert len(rows) == 1, "the speaking happened, so the run should say that it did"
    row = rows[0]
    assert row["spoke"] is True
    assert row["wav"], "the audio made for a person to listen to should be named by the row"
    assert Path(row["wav"]).exists(), "the audio named by the row should be on disk"
    assert row.get("transcribed", "") == "", "nothing heard should not be reported as heard"
    assert "wer" not in row and "levenshtein" not in row, (
        "a figure needs two things to compare, and here there is only one"
    )


def test_heard_words_still_carry_their_figures(tmp_path: Path) -> None:
    class _AListener:
        def transcribe_chunk(self, audio, sample_rate):
            class _Heard:
                text = "The machine stops."

            return _Heard()

    rows = _run_accuracy(
        _ASpokenModel(),
        _AVoiceCache(),
        _AListener(),
        "cosette",
        "tiny",
        [("simple", "The machine stops.", "a source")],
        1,
        output_dir=str(tmp_path),
    )

    assert rows[0]["wer"] == 0.0
    assert "unheard" not in rows[0]
