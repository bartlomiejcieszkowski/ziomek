"""The store module shows a run exactly as the command shows it.

`python -m ziomek.benchmark.store` and `ziomek benchmark list` answer the same question about the same
folder, so a reader who picks the wrong one should not get a different answer. The module used to carry its
own table, written before runs had kinds, which showed a speed run as a run with no speech models in it.
"""

import sys
from argparse import Namespace
from io import StringIO
from unittest.mock import patch

from ziomek.benchmark.store import create_run, save_run


def _a_store_holding_both_kinds(tmp_path) -> str:
    """A folder holding one run measured for accuracy and one measured for speed, as a path to point at."""
    store = tmp_path / "store"
    save_run(
        create_run(
            results=[{"voice": "cosette", "tts_model": "pocket_tts/english", "wer": 0.02}],
            tts_models=["pocket_tts/english"],
            stt_models=["tiny"],
        ),
        store_dir=str(store),
    )
    save_run(
        create_run(
            results=[{"voice": "af_heart", "tts_model": "kokoro_onnx", "wall_s": 0.5, "audio_s": 7.5}],
            tts_models=["kokoro_onnx"],
            kind="speed",
        ),
        store_dir=str(store),
    )
    return str(store)


def _listing_from_the_module(store_dir: str) -> str:
    from ziomek.benchmark import store as store_module

    out = StringIO()
    with (
        patch.object(sys, "argv", ["ziomek.benchmark.store", "list", "--store-dir", store_dir]),
        patch("sys.stdout", out),
    ):
        store_module.main()
    return out.getvalue()


def _listing_from_the_command(store_dir: str) -> str:
    from ziomek.cli import benchmark_list_cmd

    out = StringIO()
    with patch("sys.stdout", out):
        benchmark_list_cmd(Namespace(store_dir=store_dir))
    return out.getvalue()


def test_the_store_module_lists_a_run_as_the_command_lists_it(tmp_path):
    """A speed run stated by the module holds the same words the command states for it."""
    store_dir = _a_store_holding_both_kinds(tmp_path)

    from_command = _listing_from_the_command(store_dir)
    from_module = _listing_from_the_module(store_dir)

    assert "speed" in from_command
    assert from_module == from_command


def test_the_store_module_diffs_two_runs_as_the_command_diffs_them(tmp_path):
    """Comparing runs from the module says what the comparison says from the command."""
    store_dir = _a_store_holding_both_kinds(tmp_path)
    from ziomek.benchmark.store import list_runs

    run_ids = [run.run_id for run in list_runs(store_dir=store_dir)]

    from ziomek.benchmark import store as store_module
    from ziomek.cli import benchmark_diff_cmd

    out_command, out_module = StringIO(), StringIO()
    with patch("sys.stdout", out_command):
        benchmark_diff_cmd(Namespace(run_a=run_ids[0], run_b=run_ids[1], store_dir=store_dir))
    with (
        patch.object(sys, "argv", ["ziomek.benchmark.store", "diff", run_ids[0], run_ids[1], "--store-dir", store_dir]),
        patch("sys.stdout", out_module),
    ):
        store_module.main()

    assert out_module.getvalue() == out_command.getvalue()
