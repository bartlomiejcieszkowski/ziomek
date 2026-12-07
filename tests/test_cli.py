"""Tests for the command: what a run is told about its parts."""

from unittest.mock import patch

import pytest

from ziomek.cli import main
from ziomek.stt import stt_installed


def run_with(argv, stt_available=True):
    """Run the command with a stand-in for the run, so what it was told can be read back."""
    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.cli.stt_installed", return_value=stt_available),
        patch("ziomek.cli.run_server") as called,
    ):
        main()
    return called


class TestMcpFlagPlumbing:
    """The flags for the tools decide what the run is told about them."""

    def test_the_run_is_told_to_turn_the_tools_off_when_the_flag_is_given(self):
        called = run_with(["--no-mcp"])
        assert called.call_args.kwargs["no_mcp"] is True

    def test_the_run_is_told_to_use_stdio_when_stdio_is_stated(self):
        called = run_with(["--mcp-stdio"])
        assert called.call_args.kwargs["mcp_transport"] == "stdio"

    def test_the_run_is_not_told_to_turn_the_tools_off_when_nothing_is_stated(self):
        """Nothing stated on the command line leaves the decision to the config file."""
        called = run_with([])
        assert called.call_args.kwargs["no_mcp"] is None


class TestBrowserFlagPlumbing:
    """The flag for the page decides what the run is told about opening it."""

    def test_the_run_is_not_told_to_open_a_page_when_nothing_is_stated(self):
        """Nothing stated leaves the page closed, which is the default a run starts from."""
        called = run_with([])
        assert called.call_args.kwargs["open_browser"] is None

    def test_the_run_is_told_to_open_a_page_when_the_flag_is_given(self):
        called = run_with(["--browser"])
        assert called.call_args.kwargs["open_browser"] is True

    def test_the_command_does_not_name_the_page_flag_it_used_to_have(self):
        """The flag that only ever closed the page is gone, not kept as an inert second spelling."""
        with pytest.raises(SystemExit):
            run_with(["--no-browser"])


class TestSttInstalled:
    """Tests for the optional 'stt' extra availability check."""

    def test_the_command_says_the_speech_package_is_there_when_it_can_be_found(self):
        with patch("ziomek.stt.find_spec", return_value=object()):
            assert stt_installed() is True

    def test_false_when_package_missing(self):
        with patch("ziomek.stt.find_spec", return_value=None):
            assert stt_installed() is False


class TestSttMissingExtraWarning:
    """Option 3: warn and continue — the server still runs with STT disabled."""

    def test_warns_but_still_runs_server(self, capsys):
        called = run_with([], stt_available=False)  # must not raise SystemExit

        err = capsys.readouterr().err
        assert "stt" in err.lower()
        assert "ziomek[stt]" in err
        assert called.call_count == 1

    def test_no_warning_when_stt_available(self, capsys):
        called = run_with([])

        assert capsys.readouterr().err == ""
        assert called.call_count == 1

    def test_warns_even_with_no_gamepad(self, capsys):
        """Gamepad gating does not gate STT, so a missing extra is still reported."""
        called = run_with(["--no-gamepad"], stt_available=False)

        assert "ziomek[stt]" in capsys.readouterr().err
        assert called.call_count == 1

    def test_does_not_warn_when_stt_is_disabled(self, capsys):
        """With --no-stt we never use STT, so a missing extra is not worth reporting."""
        called = run_with(["--no-stt"], stt_available=False)

        assert capsys.readouterr().err == ""
        assert called.call_count == 1


def what_is_said_about_stt(capsys, argv, stt_available=False, work_of_the_command=None):
    """What a command writes on stderr about a missing `stt` extra, with its own work stood in for.

    The work is stood in for because the question here is only which command is told what: a command which lists
    model names, or one which measures speakings, must not start a server, fetch weights, or speak. The stand-in
    goes on the function that command would have reached, so the choice of command is still made by dispatch.
    """
    reached = work_of_the_command or "run_server"
    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.cli.stt_installed", return_value=stt_available),
        patch(f"ziomek.cli.{reached}", return_value=0) as called,
    ):
        main()
    assert called.call_count == 1, f"{argv} did not reach {reached}"
    return capsys.readouterr().err


class TestSttMissingExtraWarningGatesOnTheCommand:
    """A missing `stt` extra is worth reporting to the commands which would have used it, and to no other."""

    def test_a_command_which_only_lists_model_names_says_nothing_about_stt(self, capsys):
        err = what_is_said_about_stt(capsys, ["--list-tts-models"], work_of_the_command="list_tts_models_cmd")

        assert err == ""

    def test_a_speed_benchmark_says_nothing_about_stt(self, capsys):
        """A speed run speaks and times; it never asks a listener to come up."""
        err = what_is_said_about_stt(
            capsys,
            ["benchmark", "run", "speed", "--tts-models", "pocket_tts/english", "--voices", "vera"],
            work_of_the_command="benchmark_run_cmd",
        )

        assert err == ""

    def test_an_accuracy_benchmark_reports_the_missing_extra(self, capsys):
        """Accuracy measures what was heard, so a listener which cannot come up is the command's problem."""
        err = what_is_said_about_stt(capsys, ["benchmark", "run", "tts"], work_of_the_command="benchmark_run_cmd")

        assert "ziomek[stt]" in err

    def test_an_stt_benchmark_reports_the_missing_extra(self, capsys):
        err = what_is_said_about_stt(capsys, ["benchmark", "run", "stt"], work_of_the_command="benchmark_run_cmd")

        assert "ziomek[stt]" in err


class TestSttFlagPlumbing:
    """--no-stt reaches run_server as no_stt."""

    def test_no_stt_passed_to_run_server(self):
        called = run_with(["--no-stt"])
        assert called.call_args.kwargs["no_stt"] is True


class TestGamepadFlagPlumbing:
    """--no-gamepad reaches run_server as no_gamepad."""

    def test_no_gamepad_passed_to_run_server(self):
        called = run_with(["--no-gamepad"])
        assert called.call_args.kwargs["no_gamepad"] is True
