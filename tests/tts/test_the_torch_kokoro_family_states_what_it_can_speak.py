"""What the torch Kokoro family states about itself, without weights or a connection.

The torch package (`kokoro`) ships no voice catalog and no language table of its own — it reads voices as
individual files out of a Hugging Face cache, and its text side lives in `misaki`. So the honest answers
this family can give come from what is already on this machine: the voice files a previous run downloaded,
and nothing more. No list of voice words is written down in our code, because writing one down is how our
26 names once fell one behind Pocket TTS's 27.
"""

import pytest


@pytest.fixture(autouse=True)
def an_empty_home_the_package_would_download_to(tmp_path, monkeypatch):
    """A home the package could download to, which holds nothing.

    The voices of this family are files wherever a previous run left them, and one machine's leftovers
    would otherwise answer these assertions and another's would not. The empty folder stands for a
    machine where nothing of this model has been downloaded yet.
    """
    home = tmp_path / "package-home"
    home.mkdir()
    monkeypatch.setenv("HF_HOME", str(home))
    return home


@pytest.fixture
def a_cache_holding_two_voices(tmp_path):
    """A cache folder shaped the way Hugging Face leaves it, with two voices downloaded and another
    model's folder alongside them, so a list that read the whole tree would show it."""
    voices = tmp_path / "models--hexgrad--Kokoro-82M" / "snapshots" / "5f1b7b7" / "voices"
    voices.mkdir(parents=True)
    (voices / "af_heart.pt").write_bytes(b"not a real voice")
    (voices / "am_michael.pt").write_bytes(b"not a real voice")
    other = tmp_path / "models--kyutai--pocket-tts-without-voice-cloning" / "snapshots" / "1a2b3c" / "voices"
    other.mkdir(parents=True)
    (other / "someone_elses_voice.pt").write_bytes(b"not a real voice either")
    return tmp_path


def a_family(cache_dir: str | None = None):
    from ziomek.tts.engines.kokoro import KokoroFamily

    return KokoroFamily(cache_dir=cache_dir)


def test_a_torch_kokoro_family_not_installed_here_says_so_rather_than_making_an_instance(monkeypatch, tmp_path):
    import ziomek.tts.engines.kokoro as torch_kokoro
    from ziomek.tts.engines import FamilyNotInstalled

    monkeypatch.setattr(torch_kokoro, "find_spec", lambda name: None, raising=True)

    family = a_family(cache_dir=str(tmp_path))

    assert not family.installed()
    assert family.voices() == []
    with pytest.raises(FamilyNotInstalled) as refused:
        family.make(None)
    assert "kokoro" in str(refused.value)


def test_the_models_a_torch_kokoro_family_can_be_asked_for_are_named_by_the_repo_it_speaks_from():
    # The repo id is the word a voice or a flag writes after the engine, so it has to be the word `models()`
    # answers as well; the package decides it, not us.
    assert a_family().models() == ["hexgrad/Kokoro-82M"]


def test_the_voices_a_torch_kokoro_family_can_speak_are_the_files_already_in_the_cache_it_uses(
    a_cache_holding_two_voices,
):
    family = a_family(cache_dir=str(a_cache_holding_two_voices))

    assert family.voices() == ["af_heart", "am_michael"]


def test_a_family_asked_about_one_directory_still_answers_the_voices_the_package_keeps_elsewhere(
    tmp_path,
):
    """A directory given to the family adds a place to look, it does not close the other one.

    A run which was handed a directory still downloads this model's voices where the package puts them,
    so a printed name list which looked only in the stated directory would leave out voices the run can
    actually speak with.
    """
    stated = tmp_path / "weights-given-to-the-run"
    stated.mkdir()
    there = stated / "models--hexgrad--Kokoro-82M" / "snapshots" / "9d8e0f1" / "voices"
    there.mkdir(parents=True)
    (there / "af_sky.pt").write_bytes(b"not a real voice")

    kept_elsewhere = tmp_path / "package-home" / "models--hexgrad--Kokoro-82M" / "snapshots" / "5f1b7b7" / "voices"
    kept_elsewhere.mkdir(parents=True)
    (kept_elsewhere / "am_yolanda.pt").write_bytes(b"not a real voice")

    assert a_family(cache_dir=str(stated)).voices() == ["af_sky", "am_yolanda"], (
        "a voice the package would find was left out because it was not under the directory that was stated"
    )


def test_a_torch_kokoro_family_speaks_no_voices_before_any_are_downloaded(tmp_path):
    empty_cache = tmp_path / "empty-cache"
    empty_cache.mkdir()

    assert a_family(cache_dir=str(empty_cache)).voices() == []


def test_a_family_with_voices_only_in_the_repo_says_how_many_are_left_to_fetch(a_cache_holding_two_voices, monkeypatch):
    """One name out of many reads as a one-voice model, so the family states what it has not fetched.

    The package brings a voice down the first time it is asked for, which means the names this family can
    answer are only the ones this machine has already seen. How many more it could speak is asked of the
    repo, and stated, rather than left for a reader to guess at from a short list.
    """
    from ziomek.tts.engines import kokoro as engine

    monkeypatch.setattr(engine, "repo_voice_count", lambda cache_dir=None: 54)

    family = a_family(cache_dir=str(a_cache_holding_two_voices))

    assert family.voices() == ["af_heart", "am_michael"]
    assert family.voices_still_to_fetch() == 52, (
        "two voices are here and fifty-four are held by the model, so fifty-two remain to fetch"
    )


def test_a_family_that_cannot_ask_the_repo_states_no_number_of_voices_left_to_fetch(
    a_cache_holding_two_voices, monkeypatch
):
    """A count which could be wrong is worse than no count, since it is read as a fact about the model."""
    from ziomek.tts.engines import kokoro as engine

    monkeypatch.setattr(engine, "repo_voice_count", lambda cache_dir=None: None)

    assert a_family(cache_dir=str(a_cache_holding_two_voices)).voices_still_to_fetch() is None
