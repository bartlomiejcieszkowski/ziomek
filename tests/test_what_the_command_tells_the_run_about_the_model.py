"""What the command tells the run about the model its engine should ask for."""

import pytest

from ziomek.cli import main


def run_with(argv):
    """Run the command with a stand-in for the run, so what it was told can be read back."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.cli.stt_installed", return_value=True),
        patch("ziomek.cli.run_server") as called,
    ):
        main()
    return called


def test_the_run_is_told_which_model_to_ask_of_the_engine():
    """The word given on the command line reaches the run that starts the app."""
    called = run_with(["--tts-model", "english_2m_2026-10"])
    assert called.call_args.kwargs["tts_model"] == "english_2m_2026-10", "the named model never reached the run"


def test_a_run_told_two_models_at_once_is_not_started(capsys):
    """A name and a file stated together are refused, so no app starts to guess which was meant."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek", "--tts-model", "english", "--model-path", "C:/models/my_english.yaml"]),
        patch("ziomek.cli.stt_installed", return_value=True),
        patch("ziomek.cli.run_server") as called,
    ):
        with pytest.raises(SystemExit):
            main()
        printed = capsys.readouterr().err
    called.assert_not_called()
    assert "--tts-model" in printed and "--model-path" in printed, "the refusal did not name both flags it is about"


def test_a_model_told_for_an_engine_this_app_does_not_answer_is_refused(capsys):
    """A word naming another engine stops the command, so nothing starts to guess which engine was meant."""
    from unittest.mock import patch

    with (
        patch("sys.argv", ["ziomek", "--tts-model", "elevenlabs/english"]),
        patch("ziomek.cli.stt_installed", return_value=True),
        patch("ziomek.cli.run_server") as called,
    ):
        with pytest.raises(SystemExit):
            main()
        printed = capsys.readouterr().err
    called.assert_not_called()
    assert "elevenlabs" in printed, "the refusal did not name the engine it is about"


def test_the_models_that_can_be_chosen_are_printed_instead_of_starting_a_run(capsys):
    """Asking what could be chosen answers with the names and starts nothing."""
    run_with(["--list-tts-models"])
    printed = capsys.readouterr().out
    assert "english_2m_2026-10" in printed, "the names a run could be told were not printed"


def test_a_model_list_printed_by_two_families_states_which_family_offers_each_model(capsys):
    """Models of two families are printed apart, so a printed model is never read as one of the others."""
    from unittest.mock import patch

    from ziomek.cli import list_tts_models_cmd

    class _Family:
        def __init__(self, engine: str, names: tuple[str, ...]) -> None:
            self.engine = engine
            self._names = names

        def models(self) -> list[str]:
            return list(self._names)

    with patch(
        "ziomek.tts.engines.families",
        return_value=[_Family("pocket_tts", ("english",)), _Family("kokoro_onnx", ("kokoro-v1.0",))],
    ):
        list_tts_models_cmd(None)

    assert capsys.readouterr().out.splitlines() == ["pocket_tts/english", "kokoro_onnx/kokoro-v1.0"], (
        "a model printed by two families was not stated with the family that offers it"
    )


def test_the_printed_models_state_the_engine_each_belongs_to(capsys):
    """A printed model states the engine that would answer it, so one list can hold several."""
    run_with(["--list-tts-models"])
    printed = capsys.readouterr().out
    stated = [line for line in printed.splitlines() if "english_2m_2026-10" in line]
    assert stated == ["pocket_tts/english_2m_2026-10"], "a printed model is not stated as engine/model"
