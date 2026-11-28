"""A measurement that spoke nothing is still kept, and says so with its reasons.

The store is the artifact a reader holds — someone handed a directory of run files cannot see the console,
so a failed measurement which leaves no file reads as though nobody tried it. These runs are kept, marked
as having measured nothing, and say what was asked and what came back instead.
"""

from argparse import Namespace
from unittest.mock import patch

from ziomek.benchmark.store import list_runs, load_run
from ziomek.cli import benchmark_list_cmd
from ziomek.tts.accuracy import main as accuracy_main


class _ModelThatCannotSpeak:
    """A speech model named for a measurement and never brought up, with the reason it says itself."""

    def __init__(self) -> None:
        self.engine = "kokoro_onnx"
        self.model_name = "kokoro-v1.0"
        self.state = "failed"
        self.detail = "kokoro_onnx speaks from files on disk and none were found"
        self.key = "kokoro_onnx/kokoro-v1.0"
        self.sample_rate = 0

    @property
    def ready(self) -> bool:
        return False

    def voices(self) -> list:
        return []

    def voice_state(self, voice: str):
        raise RuntimeError("no weights were read here")

    def speak(self, state, text: str):
        raise RuntimeError("no weights were read here")

    def load(self, model=None, model_path=None) -> None:
        self.state = "failed"


class _ModelThatSpeaks:
    """A speech model which speaks audio but cannot be heard, because the listener never came up."""

    def __init__(self) -> None:
        self.engine = "pocket_tts"
        self.model_name = "english_2m_refl_2026-10"
        self.state = "ready"
        self.detail = ""
        self.key = "pocket_tts/english_2m_refl_2026-10"
        self.sample_rate = 24000

    @property
    def ready(self) -> bool:
        return True

    def voices(self) -> list:
        return ["cosette"]

    def voice_state(self, voice: str):
        return object()

    def speak(self, state, text: str):
        import numpy as np

        return np.full(6000, 0.001, dtype=np.float32)

    def load(self, model=None, model_path=None) -> None:
        self.state = "ready"


class _HeldRun:
    """A measurement run holding models which were brought up, or not."""

    def __init__(self, *instances) -> None:
        self.instances = list(instances)

    @property
    def ready(self) -> bool:
        return any(instance.ready for instance in self.instances)

    @property
    def cache_dir(self) -> str:
        return ""

    def bring_up(self, model_path: str | None = None) -> list[str]:
        return [f"{instance.key} could not be loaded" for instance in self.instances if not instance.ready]

    def cache_of(self, instance):
        class _States:
            def load_voice(self, voice):
                return object()

        return _States()

    def voices(self) -> list[str]:
        return []


def _measure(tmp_path, *instances, asked="kokoro_onnx/kokoro-v1.0"):
    """Run the measurement over these models, storing what it kept, and read the kept run back."""
    store_dir = str(tmp_path / "store")
    with (
        patch("ziomek.tts.accuracy.build_speech", return_value=(_HeldRun(*instances), [])),
        patch("ziomek.stt.STTEngine", side_effect=RuntimeError("no listener here")),
    ):
        accuracy_main(
            voices=["af_heart"] if asked.startswith("kokoro") else ["cosette"],
            tts_models=asked,
            categories=["simple"],
            iterations=1,
            stt_models=["tiny"],
            output=str(tmp_path / "rows.csv"),
            store=True,
            store_dir=store_dir,
        )

    listed = list_runs(store_dir=store_dir)
    assert len(listed) == 1, f"a measurement which stored one run is listed as {len(listed)}"
    kept = load_run(listed[0].run_id, store_dir=store_dir)
    assert kept is not None, "a measurement which stored a run could not read it back"
    return kept


def test_a_measurement_that_spoke_nothing_is_kept_as_having_measured_nothing(tmp_path):
    """The attempt survives in the files, marked as what it was."""
    kept = _measure(tmp_path, _ModelThatCannotSpeak())

    assert kept.results == [], "a model which spoke nothing has no figures to store, so this must be empty"
    assert kept.measured_nothing is True, "a run which stored no figures is not marked as measuring nothing"
    assert kept.speech_models_asked == ["kokoro_onnx/kokoro-v1.0"], (
        "a reader holding only the files cannot tell that Kokoro was asked for, since the models listed "
        "are only those which answered"
    )


def test_a_kept_run_that_measured_nothing_names_which_model_failed_and_why(tmp_path):
    """The reason is written down rather than left on a console nobody is looking at."""
    kept = _measure(tmp_path, _ModelThatCannotSpeak())

    reasons = {entry.get("tts_model"): entry for entry in kept.not_measured}
    assert "kokoro_onnx/kokoro-v1.0" in reasons, (
        f"the kept run names nothing about why it measured nothing; it answers {kept.not_measured!r}"
    )
    assert reasons["kokoro_onnx/kokoro-v1.0"]["state"] == "failed"
    assert "none were found" in reasons["kokoro_onnx/kokoro-v1.0"]["detail"]


def test_a_kept_run_says_when_the_listener_never_came_up(tmp_path):
    """A measurement where the models spoke but nothing heard them is the quietest failure of all."""
    kept = _measure(tmp_path, _ModelThatSpeaks(), asked="pocket_tts/english_2m_refl_2026-10")

    assert kept.results == [], "with no listener nothing was transcribed, so there are no figures"
    assert kept.measured_nothing is True
    stated = "\n".join(str(entry) for entry in kept.not_measured)
    assert "listener" in stated.lower(), (
        f"a measurement which heard nothing states only {kept.not_measured!r}, though every model was ready"
    )


def test_a_list_of_kept_runs_says_measured_nothing_instead_of_a_blank_figure(tmp_path, capsys):
    """The list is where a run is chosen, and a blank field there reads like a run still filling in."""
    _measure(tmp_path, _ModelThatCannotSpeak())

    benchmark_list_cmd(Namespace(store_dir=str(tmp_path / "store")))
    printed = capsys.readouterr().out
    assert "measured nothing" in printed, f"the list answers {printed!r}, which does not say what was empty"
