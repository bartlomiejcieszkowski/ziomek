"""What the benchmark command tells each tool about the models it is to measure."""

import pytest

from ziomek.cli import main


def ran_accuracy_with(argv):
    """Run the accuracy command with a stand-in for the tool, so what it was told can be read back."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.tts.accuracy.main", return_value=[]) as measured,
    ):
        main()
    return measured


def ran_hearing_tool_with(argv):
    """Run the hearing tool with a stand-in for it, so what it was told can be read back."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.stt.benchmark.main", return_value=None) as measured,
    ):
        main()
    return measured


def test_the_accuracy_command_states_which_speech_models_are_measured():
    """Several speech models can be named for one accuracy run, so the flag says speech and plural."""
    measured = ran_accuracy_with(["benchmark", "run", "tts", "--tts-models", "english,english_18m_2026-10"])
    assert measured.call_args.kwargs["tts_models"] == ["english", "english_18m_2026-10"], (
        "the named speech models never reached the tool"
    )


def test_the_accuracy_command_states_which_hearing_models_are_measured():
    """The hearing models an accuracy run measures through are named, because they are not the speech ones."""
    measured = ran_accuracy_with(["benchmark", "run", "tts", "--stt-models", "tiny"])
    assert measured.call_args.kwargs["stt_models"] == ["tiny"], "the named hearing models never reached the tool"


def test_the_hearing_tool_states_which_hearing_models_are_measured():
    """The hearing tool takes the same spelling, so one flag name never means two kinds of model."""
    measured = ran_hearing_tool_with(["benchmark", "run", "stt", "--stt-models", "tiny"])
    assert measured.call_args.kwargs["models"] == ["tiny"], "the named hearing models never reached the tool"


def test_a_benchmark_command_does_not_answer_a_flag_that_could_mean_either(capsys):
    """The old plain flag is refused rather than guessed at, so a typo cannot measure the wrong kind."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek", "benchmark", "run", "tts", "--models", "tiny"]),
        patch("ziomek.tts.accuracy.main", return_value=[]) as measured,
    ):
        with pytest.raises(SystemExit):
            main()
        printed = capsys.readouterr().err
    measured.assert_not_called()
    assert "--models" in printed, "the refusal did not name the flag it is about"
