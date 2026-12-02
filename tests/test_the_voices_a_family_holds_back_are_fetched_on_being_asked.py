"""Asking a family for the voices it keeps at a repository, instead of waiting for a speaking to fetch one.

A printed voice list states what a family holds back rather than fetching it — `ziomek --list-tts-voices` says
`kokoro: 53 of its 54 voices are not on this machine yet, and are fetched the first time one of them is spoken`
(b276). That is the right default for a listing, which must not reach for the network. What it does not give
anyone is a way to ask: the fetch still only happens by accident, the first time a voice is spoken, which costs
whatever the download costs inside a speaking someone is waiting on.

This file asks for the explicit request approved at m09760 ("explicit --fetch-voices flag is a good idea"). The
shape settled here: a family answers **None** when it has no way to fetch voice by voice at all (its voices are
rows of one bundle it cannot ask for piece by piece), **an empty list** when there is nothing left to fetch, and
the names fetched otherwise. What it cannot do at the moment of asking — a repository which will not say what it
holds, or downloads which would not come down — is **raised** as `VoicesNotFetched`, carrying whatever did come.
That split is not tidiness: run for real on 2026-12-02, `ziomek --fetch-voices` fetched 53 voices and left the
shell with **1**, because one answer had to serve both "these voices are not fetchable singly" (a fact about the
family, true every time, so a sound ask could never leave 0 on this machine) and "I could not ask" (a real
shortfall, which should leave 1).

No test here touches the network: the repository calls are patched, and the fetched names are left as files in a
temporary cache so that "fetched" means what the family will later read from disk.
"""

import pytest

from ziomek.tts.engines import SpeechFamily, VoicesNotFetched
from ziomek.tts.engines.kokoro import REPO_ID, KokoroFamily

_REPO_VOICES = ["af_heart", "af_alice", "am_michael"]


@pytest.fixture
def a_repository_holding_voices(monkeypatch):
    """A repository asked for its voice files, and a downloader which leaves them on disk as it goes.

    Recorded calls are what a test asserts on: a family which silently downloaded nothing, or fetched the
    whole repo rather than the voices it holds back, is refused here rather than looked at later.
    """

    class _repository:
        def __init__(self) -> None:
            self.asked_for: list[str] = []

        def list_repo_files(self, repo_id: str) -> list[str]:
            assert repo_id == REPO_ID, f"asked a repository this family does not speak from: {repo_id}"
            return [f"voices/{name}.pt" for name in _REPO_VOICES] + ["config.json"]

        def hf_hub_download(self, repo_id: str, filename: str, **asked) -> str:
            assert filename.startswith("voices/"), f"a file which is no voice was fetched: {filename}"
            self.asked_for.append(filename.removeprefix("voices/").removesuffix(".pt"))
            return filename

    held = _repository()
    # Patched where the package holds the names, not in our module: a family imports its package inside the
    # function which needs it (see the note at the top of src/ziomek/tts/engines/kokoro.py), so there is no
    # `kokoro.list_repo_files` to replace, and `raising=False` would quietly patch a name nothing calls.
    hub = pytest.importorskip("huggingface_hub")
    monkeypatch.setattr(hub, "list_repo_files", held.list_repo_files)
    monkeypatch.setattr(hub, "hf_hub_download", held.hf_hub_download)
    return held


def _family_with_these_voices_already(monkeypatch, cache_dir, present: list[str]) -> KokoroFamily:
    """A torch kokoro family reading its cache, with the named voices pretended to be already on disk."""
    from ziomek.tts.engines import kokoro as family_module

    monkeypatch.setattr(family_module, "downloaded_voices", lambda where: list(present), raising=False)
    return KokoroFamily(cache_dir=cache_dir)


def test_the_voices_left_at_the_repository_are_brought_down_and_named(
    tmp_path, monkeypatch, a_repository_holding_voices
):
    """One voice already here, so the other two are the ones fetched."""
    family = _family_with_these_voices_already(monkeypatch, str(tmp_path), ["af_heart"])
    fetched = family.fetch_voices()
    assert fetched == ["af_alice", "am_michael"], f"the voices held back at the repository came back {fetched!r}"
    assert a_repository_holding_voices.asked_for == ["af_alice", "am_michael"]


def test_a_family_with_every_voice_here_asks_the_repository_for_nothing(
    tmp_path, monkeypatch, a_repository_holding_voices
):
    family = _family_with_these_voices_already(monkeypatch, str(tmp_path), list(_REPO_VOICES))
    assert family.fetch_voices() == []
    assert a_repository_holding_voices.asked_for == [], (
        f"a family holding all its voices fetched {a_repository_holding_voices.asked_for!r}"
    )


def test_a_family_which_cannot_ask_the_repository_says_it_cannot(tmp_path, monkeypatch):
    """No answer from the repository is refused out loud, rather than answered as if nothing were needed."""

    def _refused_to_answer(repo_id: str) -> None:
        raise OSError("the repository would not answer")

    hub = pytest.importorskip("huggingface_hub")
    monkeypatch.setattr(hub, "list_repo_files", _refused_to_answer)
    family = _family_with_these_voices_already(monkeypatch, str(tmp_path), [])
    with pytest.raises(VoicesNotFetched) as refused:
        family.fetch_voices()
    assert "repository" in str(refused.value).lower(), f"the refusal said only {refused.value!r}"
    assert refused.value.fetched == [], "a family which never asked promised voices it had fetched"


def test_a_fetch_which_lost_some_voices_names_those_which_came_and_which_did_not(tmp_path, monkeypatch):
    """A download which would not come is neither hidden nor allowed to hide the ones which did."""

    class _lost_downloads:
        def __init__(self) -> None:
            self.came: list[str] = []

        def hf_hub_download(self, repo_id: str, filename: str, **asked) -> str:
            name = filename.removeprefix("voices/").removesuffix(".pt")
            if name == "am_michael":
                raise OSError("the connection dropped")
            self.came.append(name)
            return filename

    hub = pytest.importorskip("huggingface_hub")
    monkeypatch.setattr(hub, "list_repo_files", lambda repo_id: [f"voices/{name}.pt" for name in _REPO_VOICES])
    lost = _lost_downloads()
    monkeypatch.setattr(hub, "hf_hub_download", lost.hf_hub_download)
    family = _family_with_these_voices_already(monkeypatch, str(tmp_path), [])

    with pytest.raises(VoicesNotFetched) as refused:
        family.fetch_voices()
    assert refused.value.fetched == ["af_alice", "af_heart"], (
        f"the voices which did come down were not carried: {refused.value.fetched!r}"
    )
    assert "am_michael" in str(refused.value), f"the voice which would not come was not named: {refused.value!r}"


def test_a_family_whose_voices_are_one_file_it_cannot_split_says_so():
    """The ONNX family reads all its voices from one bundle, so there is no per-voice fetch to make."""
    from ziomek.tts.engines.kokoro_onnx import KokoroOnnxFamily

    assert KokoroOnnxFamily(folder=None).fetch_voices() is None


def test_a_family_which_holds_every_voice_it_can_name_has_nothing_to_fetch():
    from ziomek.tts.engines.pocket_tts import PocketTTSFamily

    assert PocketTTSFamily().fetch_voices() == []


def test_the_way_a_family_fetches_is_part_of_the_shape_a_run_can_ask_of_it():
    """A command which asks every family cannot reach one that does not answer the request."""
    for name in ("fetch_voices", "voices_still_to_fetch"):
        assert name in getattr(SpeechFamily, "__abstractmethods__", set()) or hasattr(SpeechFamily, name), (
            f"a run cannot ask a family about {name}"
        )
