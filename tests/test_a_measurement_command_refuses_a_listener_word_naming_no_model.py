"""A mistyped listener word has to stop a measurement before it speaks.

The speech side of a benchmark was given this check in `e9110e60`: a word naming no engine is turned away
with argparse's 2 before weights are touched. The listener side never got one, so a bad word reaches the
engine late. Measured at `9d0166de`:

```
ziomek benchmark run tts --tts-models pocket_tts/english_2m_refl_2026-10 --voices cosette \
    --categories simple --iterations 1 --stt-models nonsense
exit=0
  pocket_tts/english_2m_refl_2026-10 -> cosette/nonsense:      <- printed with nothing under it
  Generated: 2000 ms of audio in 187 ms so 10.70x faster than real-time
ValueError: Invalid model size 'nonsense', expected one of: tiny.en, tiny, base.en, base, ...
```

so the run spoke, wrote `tts_accuracy.csv`, heard nothing, and still left a shell succeeding. The check below
reads the listener's own vocabulary rather than a list kept here, because a size word and a Hub model id are
both legitimate and only the engine knows which is which.
"""

import pytest

from ziomek.cli import benchmark_run_cmd


class an_accuracy_args:
    """What the parser holds when a round trip was asked for, with one listener model named."""

    benchmark_type = "tts"
    benchmark_parser = None
    tts_models = ["pocket_tts/english_2m_refl_2026-10"]
    stt_models = ["nonsense"]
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


class an_stt_args(an_accuracy_args):
    """What the parser holds when listening quality itself was asked for."""

    benchmark_type = "stt"


def a_command_which_refuses_to_run_after_being_asked_wrong():
    """A measurement started after a refused word would have spoken for real, so it says so instead."""

    def started(*asked, **kwargs):
        raise AssertionError("a measurement was started after a listener word it should have refused")

    return started


@pytest.fixture(autouse=True)
def _no_weights_are_touched(monkeypatch):
    """Neither side of the benchmark may reach real weights in these tests."""
    from ziomek.benchmark import speed

    monkeypatch.setattr(speed, "measure_speed", a_command_which_refuses_to_run_after_being_asked_wrong())


def test_the_round_trip_refuses_a_listener_word_its_engine_does_not_answer_with_code_two(monkeypatch):
    """A word the listener cannot use is the ask being wrong, which is argparse's own code."""
    import ziomek.tts.accuracy as accuracy

    monkeypatch.setattr(accuracy, "main", a_command_which_refuses_to_run_after_being_asked_wrong())

    assert benchmark_run_cmd(an_accuracy_args()) == 2


def test_the_listening_benchmark_refuses_a_listener_word_its_engine_does_not_answer_with_code_two(monkeypatch):
    """The same word, asked of the benchmark which listens only, is refused the same way."""
    import ziomek.stt.benchmark as stt_benchmark

    monkeypatch.setattr(stt_benchmark, "main", a_command_which_refuses_to_run_after_being_asked_wrong())

    assert benchmark_run_cmd(an_stt_args()) == 2


def test_a_size_word_the_listener_answers_is_measured_as_written(monkeypatch):
    """The refusal cannot become a wall: a word the engine knows has to reach it unchanged."""
    import ziomek.tts.accuracy as accuracy

    asked: list = []

    def measured(**kwargs):
        asked.append(kwargs["stt_models"])
        return [{"voice": "cosette", "cer": 0.0}]

    monkeypatch.setattr(accuracy, "main", measured)
    args = an_accuracy_args()
    args.stt_models = ["tiny.en"]

    assert benchmark_run_cmd(args) == 0
    assert asked == [["tiny.en"]]


def test_a_model_id_from_the_hub_is_not_turned_away(monkeypatch):
    """A name with a slash in it is a repository the engine downloads from, not a mistyped size."""
    import ziomek.tts.accuracy as accuracy

    asked: list = []

    def measured(**kwargs):
        asked.append(kwargs["stt_models"])
        return [{"voice": "cosette", "cer": 0.0}]

    monkeypatch.setattr(accuracy, "main", measured)
    args = an_accuracy_args()
    args.stt_models = ["Systran/faster-whisper-large-v3"]

    assert benchmark_run_cmd(args) == 0
    assert asked == [["Systran/faster-whisper-large-v3"]]


def test_the_listener_names_the_word_it_refused_and_what_it_would_have_answered(monkeypatch, capsys):
    """A person reading the failure has to be able to see which word was wrong."""
    import ziomek.tts.accuracy as accuracy

    monkeypatch.setattr(accuracy, "main", a_command_which_refuses_to_run_after_being_asked_wrong())

    benchmark_run_cmd(an_accuracy_args())
    stated = capsys.readouterr().err
    assert "nonsense" in stated, f"the word refused was not printed: {stated!r}"


@pytest.mark.long  # starts `python -m ziomek.cli` for real, so the interpreter's import is paid
def test_the_real_command_refuses_a_listener_word_naming_no_model_with_argparse_code():
    """The refusal has to be in the command a person types, not only in the function it calls."""
    import subprocess
    import sys

    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "ziomek.cli",
            "benchmark",
            "run",
            "tts",
            "--tts-models",
            "pocket_tts/english_2m_refl_2026-10",
            "--voices",
            "cosette",
            "--categories",
            "simple",
            "--iterations",
            "1",
            "--stt-models",
            "nonsense",
        ],
        capture_output=True,
        text=True,
    )

    assert done.returncode == 2, (
        f"a listener naming no model was answered {done.returncode}: {done.stderr.strip().splitlines()[-1:]}"
    )
