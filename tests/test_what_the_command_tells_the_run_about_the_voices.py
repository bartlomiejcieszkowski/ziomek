"""What the command tells about the voices a participant can be given."""

from unittest.mock import patch

from ziomek.cli import main


def run_with(argv):
    """Run the command with a stand-in for the run, so whether anything started can be read back."""
    with (
        patch("sys.argv", ["ziomek"] + argv),
        patch("ziomek.cli.stt_installed", return_value=True),
        patch("ziomek.cli.run_server") as called,
    ):
        main()
    return called


def test_the_voices_that_can_be_chosen_are_printed_instead_of_starting_a_run(capsys):
    """Asking what voices could be given answers with the names and starts nothing."""
    called = run_with(["--list-voices"])
    printed = capsys.readouterr().out
    assert "cosette" in printed, "the voices a participant could be given were not printed"
    called.assert_not_called()


def test_the_printed_voices_state_the_engine_that_speaks_each(capsys):
    """A printed voice states its engine, so a printed line reads back as a voice name."""
    run_with(["--list-voices"])
    printed = capsys.readouterr().out
    stated = [line for line in printed.splitlines() if line.startswith("cosette")]
    assert stated == ["cosette@pocket_tts"], "a printed voice is not stated as voice@engine"


def test_the_voices_are_answered_the_same_whichever_way_the_flag_is_named(capsys):
    """The name that matches the model lister is answered too, so the two read as a pair."""
    run_with(["--list-voices"])
    short = capsys.readouterr().out
    run_with(["--list-tts-voices"])
    long = capsys.readouterr().out
    assert long == short, "the two names for the flag answered different lists"
