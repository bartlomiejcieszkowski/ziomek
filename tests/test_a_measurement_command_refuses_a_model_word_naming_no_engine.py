"""Whether a measurement command stops at a model word that names nothing this app answers.

Measured on this machine before any guard existed, each through `ziomek benchmark run speed`:

| word asked | exit | wall | what it said |
| --- | --- | --- | --- |
| `nonsense` | 1 | 4.05 s | `not measured pocket_tts/nonsense: pocket_tts/nonsense did not come ready` |
| `kokoro_onnx/` | 1 | 2.98 s | `not measured kokoro_onnx: kokoro_onnx did not come ready` |
| `notanengine/x` | 1 | 2.60 s | `notanengine names no speech family this app answers` |

So a word that states a family wrongly costs a person seconds of import and then blames the family for
not coming ready, rather than naming the mistake. `model_name_known_here` already refuses both shapes in
microseconds (measured: 0.00 ms and 0.01 ms) and the app path uses it; these tests ask the measurement paths
to use it too, before a model is brought up. A **bare** word is not refused here — telling a typo from a real
model name would mean asking every family what it holds, which costs 1.9 s of import (measured), as much as
simply trying, and would reject names a family holds but does not list.
"""

import subprocess
import sys

import pytest

from ziomek.benchmark.speed import SpeedOutcome
from ziomek.cli import benchmark_run_cmd


def _refuse_to_measure(*args, **kwargs):
    raise AssertionError("a model word naming nothing was carried into the stage that loads weights")


@pytest.fixture
def _no_measuring(monkeypatch):
    """Neither measurement runner may be reached; a test that reaches one is told so.

    The modules are imported and passed as objects rather than named by string: `monkeypatch.setattr` with a
    dotted string here left `ziomek.tts.accuracy` unimported and answered `AttributeError: 'ziomek.tts.accuracy'
    has no attribute 'main'`, while the same module imported directly answers `main` fine (both measured).
    """
    from ziomek.benchmark import speed
    from ziomek.stt import benchmark as stt_benchmark
    from ziomek.tts import accuracy

    for module in (accuracy, speed, stt_benchmark):
        monkeypatch.setattr(module, "main", _refuse_to_measure)


def _an_ask(**over):
    """Arguments as `benchmark run ...` builds them, with the fewest that both branches read."""
    fields = {
        "benchmark_type": "speed",
        "voices": ["cosette"],
        "stt_models": None,
        "tts_models": None,
        "categories": None,
        "iterations": None,
        "output": None,
        "output_dir": None,
        "store": False,
        "store_dir": None,
        "log_level": "INFO",
        "cache_dir": None,
    }
    fields.update(over)
    return type("Ask", (), fields)()


def test_a_speed_measurement_refuses_a_family_word_naming_no_model_in_it(_no_measuring):
    """A refusal is a wrong request, so it answers argparse's own code rather than the 1 of a dry run."""
    assert benchmark_run_cmd(_an_ask(tts_models="kokoro_onnx/")) == 2


def test_a_speed_measurement_refuses_a_word_naming_an_engine_this_app_does_not_answer(_no_measuring):
    assert benchmark_run_cmd(_an_ask(tts_models="notanengine/x")) == 2


def test_an_accuracy_measurement_refuses_a_word_naming_an_engine_this_app_does_not_answer(
    _no_measuring,
):
    assert benchmark_run_cmd(_an_ask(benchmark_type="tts", tts_models="notanengine/x")) == 2


def test_the_refusal_says_which_word_it_refused_and_why(_no_measuring, capsys):
    """A stop that only gives a code sends a person re-running with each word spelled out again."""
    benchmark_run_cmd(_an_ask(tts_models="kokoro_onnx/"))
    err = capsys.readouterr().err
    assert "kokoro_onnx/" in err, f"the refusal does not name the word: {err!r}"
    assert "names no model" in err, f"the refusal does not say what is wrong with it: {err!r}"


def test_a_bare_model_word_is_still_carried_to_the_measurement(monkeypatch):
    """A word with no family in it is a name for whichever family answers the plain word.

    It cannot be checked without asking every family what it holds — 1.9 s of import measured, for a list
    that need not name everything a family can speak — so the guard leaves it to the measurement itself,
    which already says plainly when nothing came of it.
    """
    carried = {}

    def answer(**asked):  # The runner is called with keywords, and answers a `SpeedOutcome`, not a list.
        carried["models"] = asked["models"]
        return SpeedOutcome(rows=[])

    from ziomek.benchmark import speed

    monkeypatch.setattr(speed, "main", answer)
    code = benchmark_run_cmd(_an_ask(tts_models="nonsense"))
    assert carried["models"] == ["nonsense"]
    assert code == 1, f"a bare word which measured nothing is still a sound request: {code}"


def test_a_word_the_app_would_accept_reaches_the_measurement_spelled_as_written(monkeypatch):
    asked = {}

    def answer(**called):  # The runner is called with keywords, so that is what a guard must not rearrange.
        asked["models"] = called["models"]
        return None

    from ziomek.benchmark import speed

    monkeypatch.setattr(speed, "main", answer)
    code = benchmark_run_cmd(_an_ask(tts_models="pocket_tts/english_2m_refl_2026-10"))
    assert asked["models"] == ["pocket_tts/english_2m_refl_2026-10"]
    assert code == 1, f"a sound ask which measured nothing should not be read as a wrong request: {code}"


def test_the_real_command_refuses_a_family_word_naming_no_model_with_argparse_code():
    """`main()` has to carry the refusal out of the process, not just return it to its caller."""
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "ziomek.cli",
            "benchmark",
            "run",
            "speed",
            "--tts-models",
            "kokoro_onnx/",
            "--voices",
            "cosette",
        ],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert "kokoro_onnx/" in done.stderr
