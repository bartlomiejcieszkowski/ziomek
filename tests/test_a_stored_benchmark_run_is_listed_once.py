"""A benchmark run kept in the store is listed once, however many times it was saved.

`ziomek benchmark list` walks the store's index, so an index holding a run twice answers that run twice
— which reads as several measurements rather than one kept twice. Saving a run which is already in the
store replaces its entry instead of adding one, and a run which is not there yet is still added.
"""

from pathlib import Path

from ziomek.benchmark.store import BenchmarkRun, create_run, list_runs, load_run, save_run


def _a_run() -> BenchmarkRun:
    return create_run(
        results=[
            {
                "model": "tiny",
                "tts_model": "pocket_tts/english",
                "voice": "cosette",
                "category": "simple",
                "levenshtein": 1.0,
                "wer": 0.0,
            }
        ],
        tts_models=["pocket_tts/english"],
        stt_models=["tiny"],
        tts_voices=["cosette"],
    )


def test_a_run_saved_twice_is_listed_once(tmp_path):
    """Saving the same run again leaves one entry for it, not two."""
    store = str(tmp_path / "store")
    run = _a_run()

    save_run(run, store_dir=store)
    save_run(run, store_dir=store)

    listed = list_runs(store_dir=store)
    assert len(listed) == 1, (
        f"a run saved twice is listed {len(listed)} times, so a reader counts one measurement as two"
    )
    assert listed[0].run_id == run.run_id


def test_a_run_saved_twice_is_still_the_run_itself(tmp_path):
    """What comes back is the run, with its figures, once rather than in pieces."""
    store = str(tmp_path / "store")
    run = _a_run()

    save_run(run, store_dir=store)
    save_run(run, store_dir=store)

    read_back = load_run(run.run_id, store_dir=store)
    assert read_back is not None, "a run saved twice came back as nothing"
    assert read_back.run_id == run.run_id
    assert len(read_back.results) == len(run.results), "a run saved twice lost or duplicated its rows"


def test_two_runs_holding_the_same_id_are_both_kept(tmp_path):
    """A run id comes from a one-second clock, so two measurements can be given the same one.

    They must not be kept in the same file, and neither may vanish from the list. The ids are stated
    here rather than left to the clock so the test says the same thing at any speed of machine.
    """
    store = str(tmp_path / "store")
    first = _a_run()
    second = _a_run()
    for index, run in enumerate((first, second), start=1):
        run.run_id = "20261127T200000Z"
        run.timestamp = f"2026-11-27T20:00:00.00000{index}+00:00"

    first_path = save_run(first, store_dir=store)
    second_path = save_run(second, store_dir=store)

    assert first_path != second_path, (
        "two measurements were written to one file, so the first is gone and the store says it never happened"
    )
    read_back = [run for run in (load_run(path.stem, store_dir=store) for path in (first_path, second_path)) if run]
    assert len(read_back) == 2, "a measurement was written and could not be read back"
    listed = list_runs(store_dir=store)
    assert len(listed) == 2, f"two measurements sharing an id are listed as {len(listed)}"
    assert sorted(run.run_id for run in read_back) == sorted(run.run_id for run in listed)


def test_runs_saved_apart_are_all_listed(tmp_path):
    """Keeping one run from being listed twice must not keep the second run out of the store."""
    store = str(tmp_path / "store")

    first_path: Path = save_run(_a_run(), store_dir=store)
    second = _a_run()
    # A run keeps the identity of its own id, so a second run is a second entry to list.
    second.run_id = f"{second.run_id}-again"
    save_run(second, store_dir=store)

    assert first_path.exists()
    listed = list_runs(store_dir=store)
    assert {run.run_id for run in listed} == {first_path.stem, second.run_id}, (
        f"two runs kept apart are listed as {sorted(run.run_id for run in listed)}"
    )
