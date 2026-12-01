"""What the Kokoro ONNX family states about itself, without weight files or a connection.

This family speaks from two files on disk — a model and a voices bundle — so what it can be asked for
depends on what the folder holds. These tests point the family at folders written by the test itself,
and hand it a session object of their own making instead of letting it open the real package, so a run
of this file needs neither the 300 MB of weights nor a network.
"""

from pathlib import Path

import pytest

from ziomek.tts.engines import FamilyNotInstalled


class FakeSession:
    """The ONNX engine object, standing in for what `kokoro_onnx.Kokoro` would open."""

    def __init__(self, voices: list[str]):
        self._voices = voices

    def get_voices(self) -> list[str]:
        return list(self._voices)


@pytest.fixture
def a_folder_with_both_files(tmp_path):
    """A folder holding the two files this family needs, under the names the package writes."""
    folder = tmp_path / "kokoro-v1.0"
    folder.mkdir()
    (folder / "kokoro-v1.0.onnx").write_bytes(b"not a real model")
    (folder / "voices-v1.0.bin").write_bytes(b"not a real voice bundle")
    return folder


def a_family(folder: Path | None = None, session=None):
    from ziomek.tts.engines.kokoro_onnx import KokoroOnnxFamily

    return KokoroOnnxFamily(folder=folder, session=session)


@pytest.fixture
def a_folder_holding_a_voice_bundle_that_can_be_read(tmp_path):
    """A folder whose voices bundle is a real archive of names, though no model was opened.

    The bundle the package writes is an archive with one entry per voice, named for that voice, so the
    names are in the file itself and reading them costs a fraction of the bundle. The bytes of a real
    bundle are not needed here; the shape of one is.
    """
    import numpy as np

    folder = tmp_path / "kokoro-v1.0"
    folder.mkdir()
    (folder / "kokoro-v1.0.onnx").write_bytes(b"not a real model")
    # The bundle is saved through an open handle, since saving to a name without the extension would
    # have that extension added and leave the family looking at an empty folder.
    with open(folder / "voices-v1.0.bin", "wb") as bundle:
        np.savez(
            bundle,
            af_heart=np.ones((510, 1, 256), np.float32),
            am_michael=np.zeros((510, 1, 256), np.float32),
        )
    return folder


def test_the_names_a_family_answers_with_nothing_loaded_come_from_the_bundle_that_holds_them(
    a_folder_holding_a_voice_bundle_that_can_be_read, monkeypatch
):
    """Naming the voices of this family must not be the same work as bringing it up.

    A printed list is asked for what a family can speak long before anything is spoken, and this family
    holds 54 names for this machine. So the names are read from the bundle, and the model is left on disk.
    """
    importorskip = pytest.importorskip("kokoro_onnx")

    def a_model_that_refuses_to_be_opened(*args, **kwargs):
        raise AssertionError("a voice list was asked for, and the model was opened to answer it")

    monkeypatch.setattr(importorskip, "Kokoro", a_model_that_refuses_to_be_opened, raising=True)

    family = a_family(folder=a_folder_holding_a_voice_bundle_that_can_be_read)

    assert family.voices() == ["af_heart", "am_michael"], (
        "the names held in the bundle were not answered, so a printed list would hide a family it can speak"
    )


def test_a_family_not_installed_here_says_so_rather_than_making_an_instance(monkeypatch, tmp_path):
    import ziomek.tts.engines.kokoro_onnx as onnx

    monkeypatch.setattr(onnx, "find_spec", lambda name: None, raising=True)

    family = a_family(folder=tmp_path)

    assert not family.installed()
    assert family.voices() == []
    with pytest.raises(FamilyNotInstalled) as refused:
        family.make(None)
    assert "kokoro_onnx" in str(refused.value)


def test_the_models_a_family_can_be_asked_for_are_the_files_its_folder_holds(a_folder_with_both_files, tmp_path):
    assert a_family(folder=a_folder_with_both_files).models() == ["kokoro-v1.0"]

    half_a_folder = tmp_path / "half-a-folder"
    half_a_folder.mkdir()
    (half_a_folder / "kokoro-v1.0.onnx").write_bytes(b"not a real model")

    assert a_family(folder=half_a_folder).models() == [], (
        "a folder missing its voices bundle cannot speak, so it must not name a model anyone could ask for"
    )


def test_the_voices_a_family_can_speak_are_read_from_the_file_that_holds_them(a_folder_with_both_files):
    family = a_family(folder=a_folder_with_both_files, session=FakeSession(["af_heart", "am_michael"]))

    assert family.voices() == ["af_heart", "am_michael"]


def test_a_family_that_has_no_voice_file_yet_speaks_no_voices_rather_than_guessing(tmp_path):
    empty_folder = tmp_path / "empty"
    empty_folder.mkdir()

    assert a_family(folder=empty_folder).voices() == []
    assert a_family(folder=None).voices() == []


def test_a_run_can_be_asked_for_the_kokoro_onnx_family_by_its_word():
    from ziomek.tts.engines import families, family_named

    assert family_named("kokoro_onnx") is not None, "the word a config or a voice states must reach a family"
    assert [family.engine for family in families()] == ["pocket_tts", "kokoro_onnx", "kokoro"], (
        "a run asks families in this order, so the family it has always asked first stays first"
    )


def test_a_family_answering_no_voices_adds_none_to_the_names_a_run_offers():
    """A family whose voice bundle was never read answers none, so the pool it joins stays as it was.

    This asks the family rather than the machine: what this machine happens to have downloaded is not
    what the family promises, and a run on another machine holds other files.
    """
    from unittest.mock import patch

    from ziomek.tts.engines import voice_words

    with patch("ziomek.tts.engines.installed_families", return_value=[a_family(folder=None)]):
        assert voice_words() == [], "a family with no bundle in hand filled the pool with names it cannot speak"
