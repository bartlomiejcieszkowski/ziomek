"""What a shell is left with when a stored measurement is asked for and refused.

A benchmark answer that refuses — two run ids not in the store, a file which does not hold figures — is meant to be
read by a person, so it prints words rather than raising. It still has to fail for anything which cannot read them:
the approved semantics for these commands are **0** when figures came out, **1** when a sound ask measured nothing,
**2** when the request itself was wrong (which argparse already answers, and which is not changed here).

Both refusals answered 0 before this file existed, measured:

```
ziomek benchmark diff nope1 nope2                → exit=0   Error: One or both runs not found
ziomek benchmark save --kind speed /tmp/bad.json → exit=0   Error reading …: Expecting value: line 1 column 1
ziomek benchmark save /tmp/bad.json              → exit=2   (argparse: --kind is required)
```

Each command is asked for through `benchmark_cmd` with the namespace argparse would have built, and once through
the module for the real code a shell sees. A temporary store directory keeps both from touching `benchmarks/`.
"""

import json
import subprocess
import sys
from types import SimpleNamespace

from ziomek.cli import benchmark_cmd

_BAD_JSON = "{ not json"


_EMPTY_ASK = {
    "benchmark_subcommand": "diff",
    "store_dir": None,
    "run_a": "nope1",
    "run_b": "nope2",
    "file": None,
    "kind": None,
    "tts_models": None,
    "stt_models": None,
    "stt_engines": None,
    "voices": None,
}


def _asked(**asked):
    """A namespace as argparse would leave it for one of these subcommands.

    Only the words the parser actually defines for that subcommand are given. A `SimpleNamespace` carries
    no defaults, and `benchmark_save_cmd` reads `args.kind`, so a namespace holding another subcommand's
    words is not the same thing as the ask which reached that command.
    """
    return SimpleNamespace(**dict(_EMPTY_ASK, **asked))


def _the_code_of(command: list[str], env_store: str | None = None) -> tuple[int, str]:
    """The code a real command leaves, and what it printed."""
    answered = subprocess.run(
        [sys.executable, "-m", "ziomek.cli", *command],
        capture_output=True,
        text=True,
        timeout=180,
    )
    return answered.returncode, answered.stdout


def test_two_run_ids_not_in_the_store_leave_a_failing_code(tmp_path):
    """The ask is sound; the store has nothing to compare."""
    store = tmp_path / "store"
    store.mkdir()
    answered = benchmark_cmd(_asked(store_dir=str(store)))
    assert answered == 1, f"a comparison of two runs which are not there was left {answered!r}"


def test_a_file_which_does_not_hold_figures_leaves_a_failing_code(tmp_path):
    """The ask is sound; the file cannot be read as figures."""
    held = tmp_path / "bad.json"
    held.write_text(_BAD_JSON, encoding="utf-8")
    answered = benchmark_cmd(_asked(benchmark_subcommand="save", file=str(held), kind="speed", store_dir=str(tmp_path)))
    assert answered == 1, f"keeping a file which holds no figures was left {answered!r}"


def test_a_file_of_figures_kept_asks_to_be_left_with_zero(tmp_path):
    """The shape which works is not changed by any of this."""
    held = tmp_path / "figures.json"
    held.write_text(json.dumps({"results": [{"tts_model": "m", "voice": "v"}]}), encoding="utf-8")
    answered = benchmark_cmd(_asked(benchmark_subcommand="save", file=str(held), kind="speed", store_dir=str(tmp_path)))
    assert answered == 0, f"figures which were kept were left {answered!r}"


def test_a_comparison_of_two_runs_which_are_there_leaves_zero(tmp_path):
    """The shape a person uses: two ids the store holds, compared, and nothing is refused."""
    from ziomek.benchmark.store import BenchmarkRun, save_run

    store = tmp_path / "store"
    store.mkdir()
    for which in ("aaa111", "bbb222"):
        save_run(
            BenchmarkRun(
                run_id=which,
                timestamp="2026-12-02T12:00:00+00:00",
                kind="speed",
                results=[{"tts_model": "m", "voice": "v", "realtime_factor": 1.0}],
            ),
            store_dir=str(store),
        )
    assert benchmark_cmd(_asked(store_dir=str(store), run_a="aaa111", run_b="bbb222")) == 0, (
        "a comparison which came out was left a failing code"
    )


def test_both_refusals_are_seen_by_a_real_command(tmp_path):
    """A script cannot tell a printed `Error:` from success unless the code says so."""
    held = tmp_path / "bad.json"
    held.write_text(_BAD_JSON, encoding="utf-8")
    store = tmp_path / "store"
    store.mkdir()

    for command, words in (
        (["benchmark", "diff", "nope1", "nope2", "--store-dir", str(store)], "not found"),
        (["benchmark", "save", "--kind", "speed", str(held), "--store-dir", str(store)], "Error reading"),
    ):
        code, printed = _the_code_of(command)
        assert words in printed, f"{command} did not say what it used to say: {printed!r}"
        assert code == 1, f"{' '.join(command)} was left {code}, though nothing was measured out of it"
