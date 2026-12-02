"""The code a benchmark leaves for the shell, and what it does not state in words.

A printed reason is read by a person. A script which asked for figures has to be told whether figures
came, and today `ziomek benchmark run speed` answers 0 whether a voice word was wrong, weights were
missing, or a family spoke nothing at all — measured at `f3b9a954`, both a bad voice word and the ONNX
family finding no files under the directory it was given ended 0. So the code carries the verdict: 0 when
speakings were measured, 1 when the ask was sound and nothing was measured. A request wrong enough to be
turned away by the parser keeps answering argparse's own 2.
"""

from unittest.mock import patch

import pytest

from ziomek.benchmark.store import BenchmarkRun
from ziomek.cli import benchmark_run_cmd, main


class an_args:
    """What the parser holds when a speed run was asked for, with nothing else set."""

    benchmark_type = "speed"
    benchmark_parser = None
    tts_models = ["pocket_tts/english_2m_refl_2026-10"]
    # A name the listener itself answers to. What a model was *called* is checked before a measurement
    # starts, and `faster-whisper` is the engine's word, not one of its models — which is the refusal this
    # file's own tests would otherwise trip over instead of testing the verdict they ask about.
    stt_models = ["tiny.en"]
    engines = ["faster-whisper"]
    voices = ["cosette"]
    categories = ["simple"]
    iterations = 1
    cache_dir = None
    output = None
    output_dir = "out"
    store = False
    store_dir = "benchmarks"
    log_level = "WARNING"


class an_accuracy_args(an_args):
    """What the parser holds when accuracy was asked of the same benchmark command."""

    benchmark_type = "tts"


class an_stt_args(an_args):
    """What the parser holds when listening quality was asked of the same benchmark command."""

    benchmark_type = "stt"


def an_outcome(rows: list, run: BenchmarkRun | None = None):
    """What a speed measurement states back: the speakings it costed, and the run it kept if asked to."""
    from ziomek.benchmark.speed import SpeedOutcome

    return SpeedOutcome(rows=rows, run=run)


def test_a_speed_measurement_which_costed_no_speaking_answers_the_code_for_measured_nothing():
    """Nothing was spoken, so there are no figures, and a script must not read that as success."""
    with patch("ziomek.benchmark.speed.main", return_value=an_outcome(rows=[])):
        assert benchmark_run_cmd(an_args()) == 1


def test_speakings_which_costed_something_answer_the_code_for_a_measurement_made():
    """The usual case, kept honest so the failing code cannot become the default."""
    rows = [{"tts_model": "pocket_tts/english", "voice": "cosette", "wall_s": 0.2, "cpu_s": 0.3}]
    with patch("ziomek.benchmark.speed.main", return_value=an_outcome(rows=rows)):
        assert benchmark_run_cmd(an_args()) == 0


def test_a_kept_run_holds_the_verdict_of_its_own_speakings():
    """A run kept with nothing in it is still a run which measured nothing, whatever it was stored for."""
    kept = BenchmarkRun(
        run_id="20261130T000000Z",
        timestamp="2026-11-30T00:00:00Z",
        results=[],
        not_measured=[{"tts_model": "kokoro_onnx"}],
    )
    with patch("ziomek.benchmark.speed.main", return_value=an_outcome(rows=[], run=kept)):
        assert benchmark_run_cmd(an_args()) == 1


def test_an_accuracy_run_which_heard_nothing_answers_the_code_for_measured_nothing():
    """Listening is the same promise to a caller: lines spoken and nothing heard is not a run made."""
    with patch("ziomek.tts.accuracy.main", return_value=[]):
        assert benchmark_run_cmd(an_accuracy_args()) == 1


def test_an_accuracy_run_which_heard_something_answers_the_code_for_a_measurement_made():
    with patch("ziomek.tts.accuracy.main", return_value=[{"voice": "cosette", "cer": 0.0}]):
        assert benchmark_run_cmd(an_accuracy_args()) == 0


def test_an_accuracy_run_which_made_audio_nobody_heard_answers_the_code_for_measured_nothing():
    """Audio no listener caught is one side of the comparison, and the comparison was what was asked for.

    A run whose listener never came up keeps the audio it made, which is a kindness to whoever wants to look
    at it — and it is not a figure. Measured at `9d0166de` with `--stt-models nonsense`: the command spoke for
    real, printed `pocket_tts/english_2m_refl_2026-10 -> cosette/nonsense:` with nothing under it, and left 0.
    """
    unheard = [{"voice": "cosette", "tts_model": "pocket_tts/english", "spoke": True, "unheard": True}]
    with patch("ziomek.tts.accuracy.main", return_value=unheard):
        assert benchmark_run_cmd(an_accuracy_args()) == 1


def test_an_accuracy_run_which_heard_one_of_several_speakings_answers_zero():
    """A run which lost some audio is still a run which compared something."""
    rows = [
        {"voice": "cosette", "tts_model": "pocket_tts/english", "spoke": True, "unheard": True},
        {"voice": "cosette", "tts_model": "pocket_tts/english", "spoke": True, "cer": 0.1},
    ]
    with patch("ziomek.tts.accuracy.main", return_value=rows):
        assert benchmark_run_cmd(an_accuracy_args()) == 0


def test_a_listening_run_which_answered_nothing_answers_the_code_for_measured_nothing():
    with patch("ziomek.stt.benchmark.main", return_value=[]):
        assert benchmark_run_cmd(an_stt_args()) == 1


def test_a_speed_measurement_states_its_speakings_even_when_nothing_was_kept():
    """The verdict is needed whether or not a run was asked to be stored.

    A measurement kept is a run with an id a reader can ask for again; one not kept has no such id, and its
    rows were therefore dropped on the way out — which left the command unable to say what it had just
    printed a reason about.
    """
    from ziomek.benchmark import speed

    measured = {
        "rows": [],
        "not_measured": [{"tts_model": "kokoro_onnx", "state": "failed", "detail": "no files"}],
        "asked": ["kokoro_onnx"],
        "bring_up": [],
    }

    with patch.object(speed, "measure_speed", return_value=measured):
        stated = speed.main(models=["kokoro_onnx"], voices=["af_heart"], categories=["simple"], iterations=1)

    assert stated is not None and stated.rows == [], (
        "a measurement which spoke nothing was answered in a way the command could not read a verdict from"
    )


def test_the_command_line_carries_the_code_of_the_measurement_it_ran():
    """`ziomek` itself has to hand the code on; a verdict which stops at the command function is lost."""
    argv = ["ziomek", "benchmark", "run", "speed", "--tts-models", "pocket_tts/english", "--voices", "cosette"]

    with (
        patch("sys.argv", argv),
        patch("ziomek.cli.benchmark_run_cmd", return_value=1) as ran,
    ):
        assert main() == 1
    assert ran.called


@pytest.mark.long  # starts `python -m ziomek.cli` for real, so the interpreter's import is paid
def test_running_the_module_leaves_the_code_of_the_measurement_it_ran():
    """The verdict has to survive the way most people start this: `python -m ziomek.cli`.

    A function's return value is only a code if something turns it into one. Running the package as a module
    called `main()` and let the answer fall on the floor, so every measurement left zero behind it however
    little it had measured — which is how both a bad voice word and a family with no weights where it looks
    ended at 0 while printing they had measured nothing.
    """
    import subprocess
    import sys

    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "ziomek.cli",
            "benchmark",
            "run",
            "speed",
            "--tts-models",
            "kokoro_onnx",
            "--voices",
            "af_heart",
            "--categories",
            "simple",
            "--iterations",
            "1",
        ],
        capture_output=True,
        text=True,
    )

    assert done.returncode == 1, (
        f"nothing was spoken and the shell was left {done.returncode}: {done.stdout.strip().splitlines()[-2:]}"
    )


@pytest.mark.long  # starts `python -m ziomek.cli` for real, so the interpreter's import is paid
def test_running_the_module_answers_zero_for_a_list_it_was_asked_to_print():
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, "-m", "ziomek.cli", "--list-tts-voices"],
        capture_output=True,
        text=True,
    )

    assert done.returncode == 0, f"a list was printed and the shell was left {done.returncode}"


def test_a_command_which_stated_what_it_was_asked_answers_zero():
    """Listing what can be spoken is not a measurement, so it has no verdict to fail at."""
    with (
        patch("sys.argv", ["ziomek", "--list-tts-voices"]),
        patch("ziomek.cli.list_voices_cmd", return_value=None),
    ):
        assert main() == 0
