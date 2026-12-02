"""A speed run prints wall time beside CPU time, and how fast it spoke against realtime."""

import pytest

from ziomek.benchmark.speed import main, print_speed_table, realtime_factor


def a_result():
    return {
        "rows": [
            {
                "kind": "speed",
                "tts_model": "fake_tts/fake-model",
                "voice": "cosette",
                "category": "simple",
                "text": "Hello there.",
                "source": "",
                "take": 1,
                "wall_s": 0.2,
                "cpu_user_s": 0.15,
                "cpu_system_s": 0.01,
                "audio_s": 2.0,
                "sample_rate": 24000,
            }
        ],
        "bring_up": [{"tts_model": "fake_tts/fake-model", "state": "loaded", "wall_s": 1.25}],
        "asked": ["fake_tts/fake-model"],
        "not_measured": [],
    }


def a_result_of_two_categories():
    """Two texts whose speeds differ, one of them long enough to hide the other in a total.

    The shape is measured, not imagined: in `benchmarks/20261128T105957Z.json` one `long` text of 322 words
    carried 358 of the run's 413 audio seconds and 23.2 of its 27.1 wall seconds, so the one summed figure a
    reader saw described that paragraph rather than the run.
    """
    result = a_result()
    long_line = dict(result["rows"][0])
    long_line.update({"category": "long", "text": "A paragraph of three hundred words.", "take": 1})
    short_line = dict(result["rows"][0])
    long_line.update({"wall_s": 2.0, "cpu_user_s": 1.9, "cpu_system_s": 0.02, "audio_s": 30.0})
    result["rows"].append(long_line)
    return result


def test_the_table_states_the_speed_of_each_category_apart(capsys):
    """One summed figure lets the longest text speak for the whole run; per-category figures cannot hide it.

    The figures per category were already stored in every kept run and never printed, so a person judging a
    measurement from the terminal read a number belonging mostly to one paragraph.
    """
    print_speed_table(a_result_of_two_categories())
    out = capsys.readouterr().out
    assert "x realtime 14.5" in out, f"the summed figure stopped being stated: {out!r}"
    stated = {line.split(":")[0].strip(): line for line in out.splitlines()}
    assert "simple" in stated and "x realtime 10.0" in stated["simple"], (
        f"the speed of the short text was not stated apart: {out!r}"
    )
    assert "long" in stated and "x realtime 15.0" in stated["long"], (
        f"the speed of the long text was not stated apart: {out!r}"
    )


def test_the_realtime_factor_is_audio_seconds_over_wall_seconds():
    assert realtime_factor(a_result()["rows"]) == pytest.approx(10.0)


def test_a_run_which_spoke_nothing_states_no_realtime_factor():
    assert realtime_factor([{"failed": True, "detail": "no weights"}]) is None


def test_the_table_states_the_voice_and_both_kinds_of_time(capsys):
    print_speed_table(a_result())
    out = capsys.readouterr().out
    assert "cosette" in out
    assert "wall 0.20" in out
    assert "cpu" in out
    assert "x realtime 10.0" in out


def test_a_run_kept_from_a_speed_measurement_states_its_kind(tmp_path, monkeypatch):
    from ziomek.benchmark.store import load_run

    monkeypatch.setattr("ziomek.benchmark.speed.measure_speed", lambda **kw: a_result())

    # The speakings come back whether or not a run was kept, and the run itself only when it was, so the kept
    # run is read off what the measurement stated.
    stated = main(
        models=["fake_tts/fake-model"],
        voices=["cosette"],
        categories=["simple"],
        iterations=1,
        store=True,
        store_dir=str(tmp_path),
    )

    assert stated is not None
    run = stated.run
    assert run is not None
    assert run.kind == "speed"
    assert load_run(run.run_id, store_dir=str(tmp_path)).kind == "speed"


def test_a_measurement_asked_without_a_voice_refuses_rather_than_keeping_nothing(tmp_path, monkeypatch, capsys):
    """A caller who names nothing to speak gets a refusal, not a stored run which measured nothing.

    A command line cannot reach this: `--voices` is required there. This is the caller in code, who could
    otherwise be handed a run id pointing at no speakings at all, next to a measurement whose families did
    fail -- which is kept on purpose.
    """

    def _never_attempted(**kwargs):
        raise AssertionError("a measurement with nothing to speak should not be attempted")

    monkeypatch.setattr("ziomek.benchmark.speed.measure_speed", _never_attempted)

    run = main(models=["kokoro_onnx"], voices=None, store=True, store_dir=str(tmp_path))

    assert run is None
    assert "no voice was named" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_a_measurement_which_spoke_nothing_is_still_kept_and_named(tmp_path, monkeypatch, capsys):
    from ziomek.benchmark.store import load_run

    empty = {
        "rows": [],
        "bring_up": [],
        "asked": ["kokoro_onnx"],
        "not_measured": [{"tts_model": "kokoro_onnx", "state": "failed", "detail": "no weights"}],
    }
    monkeypatch.setattr("ziomek.benchmark.speed.measure_speed", lambda **kw: empty)

    stated = main(
        models=["kokoro_onnx"],
        voices=["af_heart"],
        categories=None,
        iterations=1,
        store=True,
        store_dir=str(tmp_path),
    )

    assert stated is not None
    run = stated.run
    assert run is not None and run.measured_nothing is True
    assert "measured nothing" in capsys.readouterr().out
    assert load_run(run.run_id, store_dir=str(tmp_path)).not_measured == empty["not_measured"]
