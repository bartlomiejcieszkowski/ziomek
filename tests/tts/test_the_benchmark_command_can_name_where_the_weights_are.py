"""The benchmark command is how a person measures, so it has to accept what the measurement needs.

`ziomek benchmark run tts` reaches the measurement through the command line, and a family which speaks
from files on disk cannot be measured unless the directory holding those files can be named here too.
Naming it in the module alone leaves the command unable to ask for Kokoro at all.
"""

import sys
from unittest.mock import patch

import ziomek.cli as cli


def test_the_benchmark_command_passes_a_named_cache_directory_to_the_measurement():
    """`--cache-dir` on the command reaches the measurement it drives."""
    seen: dict = {}

    def measured(**kwargs):
        seen.update(kwargs)
        return []

    with (
        patch("ziomek.tts.accuracy.main", side_effect=measured),
        patch.object(
            sys,
            "argv",
            [
                "ziomek",
                "benchmark",
                "run",
                "tts",
                "--tts-models",
                "kokoro_onnx/kokoro-v1.0",
                "--cache-dir",
                "C:/where/weights/are/held",
            ],
        ),
    ):
        cli.main()

    assert seen, "the benchmark command never reached the measurement"
    assert seen.get("cache_dir") == "C:/where/weights/are/held", (
        "`ziomek benchmark run tts` cannot name where weights are held, so a family speaking from files "
        "on disk cannot be measured through the command that exists for measuring"
    )
