"""Runs of different kinds are kept apart when a reader compares them or lists them.

A figure read out of a stored run means nothing until you know what it was measured over, and the two kinds
of row here share no field: an accuracy row holds a word error rate, a speed row holds a wall-clock time.
So comparing them has to be refused rather than answered with zeros, and a listed run has to say which kind
it is rather than showing a blank where its models would be.
"""

from argparse import Namespace

import ziomek.benchmark.speed as speed
from ziomek.benchmark.store import create_run, diff_runs, load_run, print_diff, save_run
from ziomek.cli import benchmark_list_cmd


def _speed_rows(wall_s: float) -> list[dict]:
    return [
        {
            "kind": speed.KIND,
            "tts_model": "kokoro_onnx",
            "voice": "af_heart",
            "category": "simple",
            "take": 1,
            "wall_s": wall_s,
            "cpu_user_s": wall_s * 0.9,
            "cpu_system_s": 0.05,
            "audio_s": 2.0,
            "sample_rate": 24000,
        }
    ]


def _accuracy_rows() -> list[dict]:
    return [
        {
            "engine": "pocket_tts",
            "model": "english_2m_refl_2026-10",
            "voice": "cosette",
            "category": "simple",
            "text": "The quick brown fox.",
            "wer": 0.0,
            "cer": 0.0,
            "levenshtein": 1.0,
        }
    ]


def test_a_speed_run_is_not_diffed_against_an_accuracy_run(tmp_path):
    fast = create_run(
        results=_speed_rows(1.0),
        tts_models=["kokoro_onnx"],
        stt_models=[],
        kind=speed.KIND,
    )
    accurate = create_run(
        results=_accuracy_rows(),
        tts_models=["pocket_tts/english_2m_refl_2026-10"],
        stt_models=["tiny"],
    )
    save_run(fast, store_dir=str(tmp_path))
    save_run(accurate, store_dir=str(tmp_path))

    diff = diff_runs(fast.run_id, accurate.run_id, store_dir=str(tmp_path))

    assert "kind_mismatch" in diff
    reason = diff["kind_mismatch"]
    assert fast.run_id in reason
    assert accurate.run_id in reason
    assert "speed" in reason
    assert "accuracy" in reason


def test_the_reason_a_diff_was_refused_is_what_gets_printed(tmp_path, capsys):
    fast = create_run(results=_speed_rows(1.0), tts_models=["kokoro_onnx"], stt_models=[], kind=speed.KIND)
    accurate = create_run(results=_accuracy_rows(), tts_models=["pocket_tts/english"], stt_models=["tiny"])
    save_run(fast, store_dir=str(tmp_path))
    save_run(accurate, store_dir=str(tmp_path))

    print_diff(diff_runs(fast.run_id, accurate.run_id, store_dir=str(tmp_path)))

    printed = capsys.readouterr().out
    assert "speed" in printed and "accuracy" in printed
    assert "WER" not in printed


def test_two_runs_of_the_same_kind_are_still_compared(tmp_path):
    # Each run speaks the same line twice, so a diff which keyed one speakings against another would
    # report a difference that is only "this run measured the line once and that run twice". What is being
    # asked is whether the same model, voice and line cost more in one run than the other, summed.
    first = create_run(
        results=_speed_rows(1.0) + _speed_rows(1.0), tts_models=["kokoro_onnx"], stt_models=[], kind=speed.KIND
    )
    second = create_run(
        results=_speed_rows(1.5) + _speed_rows(1.5), tts_models=["kokoro_onnx"], stt_models=[], kind=speed.KIND
    )
    save_run(first, store_dir=str(tmp_path))
    save_run(second, store_dir=str(tmp_path))

    diff = diff_runs(first.run_id, second.run_id, store_dir=str(tmp_path))

    assert "kind_mismatch" not in diff
    assert diff["diffs"], "a speed run which speaks slower than another is worth reporting"
    changed = diff["diffs"][0]
    assert changed["status"] == "changed"
    assert abs(changed["wall_diff"] - 1.0) < 0.001
    assert abs(changed["cpu_diff"] - 0.9) < 0.001


def test_a_stored_speed_run_says_which_kind_it_is(tmp_path, capsys):
    # A run read back from disk is what the list printer sees, so the kind has to survive the round trip.
    run = create_run(
        results=_speed_rows(1.0) + _speed_rows(1.0),
        tts_models=["kokoro_onnx"],
        stt_models=[],
        kind=speed.KIND,
    )
    path = save_run(run, store_dir=str(tmp_path))
    assert load_run(run.run_id, store_dir=str(tmp_path)) is not None

    benchmark_list_cmd(Namespace(store_dir=str(tmp_path)))

    printed = capsys.readouterr().out
    assert "speed" in printed
    assert path.name.endswith(".json")
