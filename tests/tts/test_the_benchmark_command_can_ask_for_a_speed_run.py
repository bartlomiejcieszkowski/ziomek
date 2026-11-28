"""A speed run asked for from the command line reaches the speed measurement.

The command line is where a name stops being a word in a test and becomes a thing a person types, so
these tests read the flags back rather than trusting that argparse was given them.
"""

import sys

from ziomek.cli import main


def test_the_speed_command_passes_the_names_it_was_given(monkeypatch, capsys):
    seen = {}

    def answer(**kw):
        seen.update(kw)

    monkeypatch.setattr("ziomek.benchmark.speed.main", answer)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ziomek",
            "benchmark",
            "run",
            "speed",
            "--tts-models",
            "pocket_tts/english_2m_refl_2026-10",
            "--voices",
            "cosette",
            "--categories",
            "simple",
            "names",
            "--iterations",
            "2",
        ],
    )

    main()

    assert seen["models"] == ["pocket_tts/english_2m_refl_2026-10"]
    assert seen["voices"] == ["cosette"]
    assert seen["categories"] == ["simple", "names"]
    assert seen["iterations"] == 2


def test_a_speed_run_can_name_where_the_weights_are_held(monkeypatch):
    seen = {}

    def answer(**kw):
        seen.update(kw)

    monkeypatch.setattr("ziomek.benchmark.speed.main", answer)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ziomek",
            "benchmark",
            "run",
            "speed",
            "--tts-models",
            "kokoro_onnx",
            "--voices",
            "af_heart",
            "--cache-dir",
            "C:/weights/here",
        ],
    )

    main()

    assert seen["cache_dir"] == "C:/weights/here"


def test_naming_a_type_that_is_not_there_prints_help(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        ["ziomek", "benchmark", "run"],
    )

    main()

    printed = capsys.readouterr().out
    assert "usage:" in printed
    assert "speed" in printed
