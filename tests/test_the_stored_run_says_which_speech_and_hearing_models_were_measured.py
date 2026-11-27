"""The store's own command names which kind of model each flag is about.

A stored run holds both speech models and hearing models, and one plain flag could not say which kind it
named — the runners refuse that spelling, and this command was the last one that still accepted it.
"""

import json
import sys
from pathlib import Path

import pytest

from ziomek.benchmark.store import main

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


def a_stored_run(tmp_path: Path, stated: list[str]) -> dict:
    """What the save command stored after being told in `stated`, read back from disk.

    The file it reads is kept in its own folder, because the stored run lands beside whatever else sits in
    the store folder and a reader here has to be able to tell which file it was asked to write.
    """
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    result_file = incoming / "results.json"
    result_file.write_text(json.dumps(MEASURED), encoding="utf-8")
    store = tmp_path / "store"
    old_argv = sys.argv
    sys.argv = ["store.py", "save", str(result_file), *stated, "--store-dir", str(store)]
    try:
        main()
    finally:
        sys.argv = old_argv

    runs = [path for path in store.glob("*.json") if path.name != "index.json"]
    assert len(runs) == 1, f"expected one stored run, found {[path.name for path in runs]}"
    return json.loads(runs[0].read_text(encoding="utf-8"))


def test_the_store_command_names_which_speech_models_were_measured(tmp_path):
    """The models that spoke are stored as speech models, under the spelling the runners use."""
    run = a_stored_run(tmp_path, ["--tts-models", "english_2m_2026-10", "kokoro-v1.0"])
    assert run["tts_models"] == ["english_2m_2026-10", "kokoro-v1.0"], (
        "a stored run said nothing about which models spoke, so two runs of different speech models "
        "read the same in the index"
    )


def test_the_store_command_names_which_hearing_models_were_measured(tmp_path):
    """The models that listened are stored under the same kind of spelling, naming hearing."""
    run = a_stored_run(tmp_path, ["--stt-models", "tiny.en"])
    assert run["stt_models"] == ["tiny.en"]


def test_the_store_command_refuses_a_flag_that_could_mean_either(tmp_path):
    """The old plain flag is refused rather than guessed at, so a typo cannot store the wrong kind."""
    with pytest.raises(SystemExit):
        a_stored_run(tmp_path, ["--models", "tiny"])
