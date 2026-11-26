"""What the torch Kokoro family states about itself, without weights or a connection.

The torch package (`kokoro`) ships no voice catalog and no language table of its own — it reads voices as
individual files out of a Hugging Face cache, and its text side lives in `misaki`. So the honest answers
this family can give come from what is already on this machine: the voice files a previous run downloaded,
and nothing more. No list of voice words is written down in our code, because writing one down is how our
26 names once fell one behind Pocket TTS's 27.
"""

import pytest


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


def test_a_torch_kokoro_family_speaks_no_voices_before_any_are_downloaded(tmp_path):
    empty_cache = tmp_path / "empty-cache"
    empty_cache.mkdir()

    assert a_family(cache_dir=str(empty_cache)).voices() == []
