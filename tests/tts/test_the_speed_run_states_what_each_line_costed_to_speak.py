"""What a family costs to speak, measured with no listener in the way."""

import numpy as np

from ziomek.benchmark.speed import measure_bring_up, measure_takes
from ziomek.tts.engines import Voice
from ziomek.tts.voice import VoiceStateCache


class Spoken:
    """A speech instance which answers with a fixed length of audio."""

    engine = "pocket_tts"

    def __init__(self, seconds=1.0, rate=24000):
        self.key = "pocket_tts/english"
        self.sample_rate = rate
        self.model_name: str | None = "english"
        self.state = "loaded"
        self.detail = ""
        self._seconds = seconds

    @property
    def ready(self) -> bool:
        return True

    def load(self, model=None, model_path=None):
        return

    def voices(self) -> list[Voice]:
        return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

    def voice_state(self, voice):
        return {"voice": voice}

    def speak(self, state, text):
        return np.zeros(int(self._seconds * self.sample_rate), dtype=np.float32)


def a_voice_cache():
    return VoiceStateCache(Spoken())


def test_a_spoken_line_states_the_time_it_took_and_the_audio_it_made():
    rows = measure_takes(
        Spoken(),
        a_voice_cache(),
        "cosette",
        [("simple", "Hello, how are you today?", "")],
        iterations=1,
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["kind"] == "speed"
    assert row["tts_model"] == "pocket_tts/english"
    assert row["voice"] == "cosette"
    assert row["category"] == "simple"
    assert row["take"] == 1
    assert row["sample_rate"] == 24000
    assert row["audio_s"] == 1.0
    assert row["wall_s"] > 0.0
    assert row["cpu_user_s"] >= 0.0


def test_a_line_asked_for_twice_states_two_takes():
    rows = measure_takes(Spoken(), a_voice_cache(), "cosette", [("simple", "Hello there.", "")], iterations=2)

    assert [row["take"] for row in rows] == [1, 2]


def test_a_line_a_family_cannot_speak_is_kept_as_a_failure_with_its_reason():
    class Cannot:
        key = "kokoro_onnx"
        sample_rate = 24000

        def speak(self, state, text):
            raise RuntimeError("no weights here")

    rows = measure_takes(Cannot(), a_voice_cache(), "af_heart", [("simple", "Hello.", "")], iterations=1)

    assert rows[0]["failed"] is True
    assert rows[0]["detail"] == "no weights here"
    assert "wall_s" not in rows[0]


def test_getting_a_family_ready_states_the_time_it_took():
    entry = measure_bring_up(Spoken())

    assert entry["tts_model"] == "pocket_tts/english"
    assert entry["state"] == "loaded"
    assert entry["wall_s"] >= 0.0
    assert entry["cpu_user_s"] >= 0.0


def test_a_family_which_cannot_get_ready_states_so_instead_of_a_time():
    class NotHere:
        key = "kokoro"
        state = "failed"
        detail = "kokoro is not installed here"
        model_name = None

        def load(self, model=None, model_path=None):
            raise RuntimeError("kokoro is not installed here")

    entry = measure_bring_up(NotHere())

    assert entry["wall_s"] == 0.0
    assert entry["detail"] == "kokoro is not installed here"
