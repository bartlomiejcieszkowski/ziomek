"""A measurement told where weights live measures the family that keeps them there.

A speech family may answer from files held on disk under a cache directory. A person running this
measurement has to be able to say where those files are, since nothing else tells the measurement — it
reads no settings and no environment, so a cache directory named for the app reaches it nowhere.
"""

import sys
from unittest.mock import patch

from ziomek.tts.accuracy import main as accuracy_main


class _RecordedBuild:
    """The ask for speech, read back as it was made."""

    def __init__(self) -> None:
        self.asked: list[dict] = []

    def __call__(self, models, allow_several, make=None, cache_dir=None):
        self.asked.append({"models": list(models), "cache_dir": cache_dir})
        return _HeldRun(), []


class _HeldRun:
    """A measurement run holding nothing that came up, so no weights are read."""

    instances: list = []
    ready = False

    @property
    def cache_dir(self) -> str:
        return ""

    def bring_up(self, model_path: str | None = None) -> list[str]:
        return []

    def voices(self) -> list[str]:
        return []


def test_a_measurement_asked_for_a_cache_directory_gives_it_to_the_models_it_builds(tmp_path):
    """Where a family keeps its files is asked of the measurement, so it has to reach the build."""
    recorded = _RecordedBuild()

    with (
        patch("ziomek.tts.accuracy.build_speech", side_effect=recorded),
        patch("ziomek.stt.STTEngine", side_effect=RuntimeError("no listener here")),
    ):
        accuracy_main(
            voices=["af_heart"],
            tts_models="kokoro-v1.0",
            cache_dir="C:/where/weights/are/held",
            output=str(tmp_path / "cache_dir_asked.csv"),
        )

    assert recorded.asked, "the measurement never asked for the speech it was told to measure"
    assert recorded.asked[0]["cache_dir"] == "C:/where/weights/are/held", (
        "a measurement told where weights are held did not pass that on, so a family speaking from "
        "files on disk is reported as absent"
    )


def test_a_measurement_run_from_a_command_line_can_be_told_where_the_weights_are(tmp_path):
    """The same place is stated by a flag, since this tool is run from a command line."""
    recorded = _RecordedBuild()
    csv_path = tmp_path / "from_a_command_line.csv"

    with (
        patch("ziomek.tts.accuracy.build_speech", side_effect=recorded),
        patch("ziomek.stt.STTEngine", side_effect=RuntimeError("no listener here")),
        patch.object(
            sys,
            "argv",
            [
                "accuracy",
                "--voices",
                "af_heart",
                "--tts-models",
                "kokoro-v1.0",
                "--cache-dir",
                "C:/where/weights/are/held",
                "--output",
                str(csv_path),
            ],
        ),
    ):
        accuracy_main()

    assert recorded.asked, "a measurement run from a command line never asked for the speech it was told"
    assert recorded.asked[0]["cache_dir"] == "C:/where/weights/are/held", (
        "`--cache-dir` was accepted without reaching the speech the measurement builds"
    )
