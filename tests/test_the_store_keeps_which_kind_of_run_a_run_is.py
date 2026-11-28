"""A stored run states what kind of measurement it holds, so a speed run is never read as accuracy."""

from ziomek.benchmark.store import BenchmarkRun, create_run


def test_a_run_written_without_a_kind_is_read_as_accuracy():
    run = BenchmarkRun(run_id="20261128T101010Z", timestamp="2026-11-28T10:10:10+00:00")
    assert run.kind == ""


def test_a_run_kept_as_speed_keeps_that_kind_when_loaded(tmp_path):
    from ziomek.benchmark.store import load_run, save_run

    run = create_run(
        results=[{"tts_model": "pocket_tts", "voice": "cosette", "category": "simple", "wall_s": 0.2}],
        tts_models=["pocket_tts"],
        kind="speed",
    )
    save_run(run, store_dir=str(tmp_path))
    assert load_run(run.run_id, store_dir=str(tmp_path)).kind == "speed"
