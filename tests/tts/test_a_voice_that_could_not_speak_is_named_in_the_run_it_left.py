"""A voice a family could not speak with is named in the run it left behind.

A measurement asks a family to speak with several voices. One of them can fail — a name the family does
not hold, weights which refuse a request, terms not accepted — while the same family speaks fine with
another. The family then measured something, so nothing about the whole run is marked, and unless the
refusal is written down the kept run reads as though only the voices which worked had been asked for. The
store is what a reader holds, so this is where the refusal belongs, beside the figures it did not produce.
"""

from types import SimpleNamespace
from unittest.mock import patch

from ziomek.benchmark.store import list_runs, load_run
from ziomek.tts.accuracy import main as accuracy_main


class _ModelWithOneVoiceThatWillNotSpeak:
    """A family which speaks with one voice and refuses another, in its own words."""

    engine = "pocket_tts"
    model_name = "english_2m_refl_2026-10"
    state = "ready"
    detail = ""
    key = "pocket_tts/english_2m_refl_2026-10"
    sample_rate = 24000

    @property
    def ready(self) -> bool:
        return True

    def voices(self) -> list:
        return ["cosette"]

    def voice_state(self, voice: str):
        if voice != "cosette":
            raise RuntimeError("we could not download the weights for the model with voice cloning")
        return object()

    def speak(self, state, text: str):
        import numpy as np

        return np.full(6000, 0.001, dtype=np.float32)

    def load(self, model=None, model_path=None) -> None:
        self.state = "ready"


class _HearingThatWorks:
    """A listener which came up and hears something, so the run has figures to keep."""

    def start_from_file(self) -> None:
        return None

    def reconfigure(self, engine: str, model: str) -> None:
        return None

    def transcribe_chunk(self, audio, sample_rate: int):
        return SimpleNamespace(text="The quick brown fox jumps over the lazy dog.")

    def shutdown(self) -> None:
        return None


class _HeldRun:
    def __init__(self, *instances) -> None:
        self.instances = list(instances)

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
            def load_voice(self, voice):
                if voice != "cosette":
                    raise RuntimeError("we could not download the weights for the model with voice cloning")
                return object()

        return _States()

    def voices(self) -> list[str]:
        return ["cosette"]


def _measure_with_one_refused_voice(tmp_path):
    """Ask one family to speak with a voice it holds and one it refuses, and read back what it kept."""
    store_dir = str(tmp_path / "store")
    with (
        patch(
            "ziomek.tts.accuracy.build_speech",
            return_value=(_HeldRun(_ModelWithOneVoiceThatWillNotSpeak()), []),
        ),
        patch("ziomek.stt.STTEngine", return_value=_HearingThatWorks()),
    ):
        accuracy_main(
            voices=["cosette", "af_heart"],
            tts_models="pocket_tts/english_2m_refl_2026-10",
            categories=["simple"],
            iterations=1,
            stt_models=["tiny", "base"],
            output=str(tmp_path / "rows.csv"),
            store=True,
            store_dir=store_dir,
        )

    listed = list_runs(store_dir=store_dir)
    assert len(listed) == 1, f"a measurement which stored one run is listed as {len(listed)}"
    kept = load_run(listed[0].run_id, store_dir=store_dir)
    assert kept is not None, "a measurement which stored a run could not read it back"
    return kept


def test_a_run_which_spoke_with_one_voice_kept_its_figures(tmp_path):
    """The voice which worked is not unmade by the one which did not."""
    kept = _measure_with_one_refused_voice(tmp_path)

    spoken_voices = {row["voice"] for row in kept.results}
    assert "cosette" in spoken_voices, f"the run kept {kept.results!r}, which holds no voice which spoke"


def test_a_voice_which_refused_to_speak_is_named_with_its_reason_in_the_kept_run(tmp_path):
    """A reader holding only the files can tell that this voice was asked for and never spoke."""
    kept = _measure_with_one_refused_voice(tmp_path)

    refused = [entry for entry in kept.not_measured if entry.get("voice") == "af_heart"]
    assert len(refused) == 1, f"a voice which refused to speak is stated as {kept.not_measured!r}"
    assert refused[0]["tts_model"] == "pocket_tts/english_2m_refl_2026-10"
    assert refused[0]["state"] == "failed"
    assert "voice cloning" in refused[0]["detail"], f"the reason is missing from {refused[0]!r}"


def test_a_voice_which_refused_to_speak_is_stated_once_however_many_listeners_were_asked(tmp_path):
    """The refusal comes from the voice, so repeating it under each hearing model reads as several failures."""
    kept = _measure_with_one_refused_voice(tmp_path)

    refused = [entry for entry in kept.not_measured if entry.get("voice") == "af_heart"]
    assert len(refused) == 1, (
        f"one voice refusing to speak is stated {len(refused)} times, though two listeners were asked for it"
    )


def test_a_run_with_no_listener_blames_the_listener_rather_than_every_voice(tmp_path):
    """A voice which errored because nothing heard it is not a voice which refused to speak."""
    store_dir = str(tmp_path / "store")
    with (
        patch(
            "ziomek.tts.accuracy.build_speech",
            return_value=(_HeldRun(_ModelWithOneVoiceThatWillNotSpeak()), []),
        ),
        patch("ziomek.stt.STTEngine", side_effect=RuntimeError("no listener here")),
    ):
        accuracy_main(
            voices=["cosette"],
            tts_models="pocket_tts/english_2m_refl_2026-10",
            categories=["simple"],
            iterations=1,
            stt_models=["tiny"],
            output=str(tmp_path / "rows.csv"),
            store=True,
            store_dir=store_dir,
        )

    listed = list_runs(store_dir=store_dir)
    kept = load_run(listed[0].run_id, store_dir=store_dir)
    assert kept is not None
    named_voices = [entry for entry in kept.not_measured if "voice" in entry]
    assert named_voices == [], (
        f"with no listener every voice is stated as though it failed; the run says {kept.not_measured!r}"
    )


def test_a_voice_which_refused_to_speak_is_stated_while_the_run_is_being_printed(tmp_path, capsys):
    """A person watching a run should not have to open the file to learn two combinations never ran."""
    _measure_with_one_refused_voice(tmp_path)

    printed = capsys.readouterr().out
    stated = [line for line in printed.splitlines() if "af_heart" in line and "nothing spoken" in line]
    assert stated, (
        f"nothing printed says that af_heart spoke nothing, though the voice is named elsewhere; "
        f"the printout ends {printed.splitlines()[-6:]!r}"
    )
