"""A run built from a results file is written by one command, however it is reached.

`python -m ziomek.benchmark.store save FILE` could do this and `ziomek benchmark` could not, so the only way to keep a
run from a file was through the module — while that same module's listing and comparing already ask the command. The
command now writes such a run and states which kind it is, and the module hands this over as it hands over those.
"""

import json
from pathlib import Path
from unittest.mock import patch

from ziomek.benchmark.store import main as store_main
from ziomek.cli import main

MEASURED = {
    "results": [
        {
            "text": "hello",
            "transcribed": "hello",
            "wer": 0.0,
            "levenshtein": 1.0,
            "tts_model": "pocket_tts/english_2m_2026-10",
            "voice": "cosette",
            "stt_model": "tiny.en",
            "source": "",
        }
    ]
}

STATED = ["--kind", "accuracy", "--tts-models", "english_2m_2026-10", "--stt-models", "tiny.en", "--voices", "cosette"]


def _incoming_file(tmp_path: Path) -> Path:
    """The results file to be read, kept away from the store folder so a reader can tell them apart."""
    incoming = tmp_path / "incoming"
    incoming.mkdir(exist_ok=True)  # two entries asking for the same file in one test is the point of one of them
    result_file = incoming / "results.json"
    result_file.write_text(json.dumps(MEASURED), encoding="utf-8")
    return result_file


def _one_stored_run(store: Path) -> dict:
    runs = [path for path in store.glob("*.json") if path.name != "index.json"]
    assert len(runs) == 1, f"expected one stored run, found {[path.name for path in runs]}"
    return json.loads(runs[0].read_text(encoding="utf-8"))


def _run_saved_by_the_command(tmp_path: Path, stated: list[str], store_name: str = "by-command") -> dict:
    store = tmp_path / store_name
    with patch(
        "sys.argv", ["ziomek", "benchmark", "save", str(_incoming_file(tmp_path)), *stated, "--store-dir", str(store)]
    ):
        main()
    return _one_stored_run(store)


def _run_saved_by_the_module(tmp_path: Path, stated: list[str]) -> dict:
    store = tmp_path / "by-module"
    with patch("sys.argv", ["store.py", "save", str(_incoming_file(tmp_path)), *stated, "--store-dir", str(store)]):
        store_main()
    return _one_stored_run(store)


def test_the_command_writes_a_run_from_a_results_file(tmp_path):
    """`ziomek benchmark save FILE` keeps a run, so this no longer needs the module."""
    run = _run_saved_by_the_command(tmp_path, STATED)

    # `accuracy` is stored as the store's own spelling of it, which is nothing at all: a run which carries no kind
    # word is read as accuracy, and a file-saved run carrying the word would refuse to be compared with one the
    # runner made. The word is for the person writing; the spelling belongs to the store.
    assert run["kind"] == "", (
        f"an accuracy run was stored as {run['kind']!r}, so it could not be diffed against one made by a runner"
    )
    assert run["tts_models"] == ["english_2m_2026-10"], "the models which spoke were not kept"
    assert run["stt_models"] == ["tiny.en"], "the models which heard were not kept"
    assert run["tts_voices"] == ["cosette"], "the voices which spoke were not kept"
    assert len(run["results"]) == 1, "the measurement itself was not kept"


def test_a_speed_run_written_from_a_file_says_what_it_is(tmp_path):
    """A speed run kept from a file carries its kind, since reading it as accuracy would ask it for word errors."""
    from ziomek.benchmark.store import SPEED_KIND

    run = _run_saved_by_the_command(
        tmp_path,
        ["--kind", "speed", "--tts-models", "english_2m_2026-10", "--voices", "cosette"],
        store_name="by-command-speed",
    )

    assert run["kind"] == SPEED_KIND, (
        f"a speed run was stored as {run['kind']!r}, so listing and comparing would read it as one which compared words"
    )


def test_a_run_written_from_a_file_compares_with_one_a_runner_made(tmp_path):
    """The two ways an accuracy run comes to be in the store can still be measured against each other."""
    from ziomek.benchmark.store import create_run, diff_runs, save_run

    saved = _run_saved_by_the_command(tmp_path, STATED)
    store = tmp_path / "by-command"
    made = create_run(
        results=MEASURED["results"],
        tts_models=["english_2m_2026-10"],
        stt_models=["tiny.en"],
        tts_voices=["cosette"],
    )
    save_run(made, store_dir=str(store))

    diff = diff_runs(saved["run_id"], made.run_id, store_dir=str(store))

    assert "kind_mismatch" not in diff, f"two accuracy runs would not compare: {diff.get('kind_mismatch')}"


def test_a_file_saved_by_either_entry_holds_the_same_measurement(tmp_path):
    """The module and the command write the same run from the same file, so one answer is being given twice."""
    by_command = _run_saved_by_the_command(tmp_path, STATED)
    by_module = _run_saved_by_the_module(tmp_path, STATED)

    for field in ("kind", "tts_models", "stt_models", "tts_voices", "not_measured", "results"):
        assert by_module[field] == by_command[field], (
            f"{field} read differently through the two entries: {by_module[field]!r} against {by_command[field]!r}"
        )
