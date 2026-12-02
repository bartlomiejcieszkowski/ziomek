"""Asking the app, in words, for the voices a family keeps at its repository.

A printed voice list only states what a family holds back (b276), and a family now answers `fetch_voices` for
someone who wants the voices in hand (the same day). This file is the way a person asks — `ziomek --fetch-voices`
— which is what was approved at m09760 ("explicit --fetch-voices flag is a good idea").

Four things are held to here, because the family layer leaves more than one answer and a command may quietly
collapse them into one: **what was fetched is named**, so a person knows which voices are now on this machine;
**a family which had nothing to fetch says so plainly** rather than printing nothing, which would read as a
failure; **a family whose voices are not fetchable singly is said so and still leaves 0** — it is a fact about how
that family keeps its voices, true on every run, so leaving 1 would mean this command could never succeed on a
machine which has such a family (which is exactly the bug found by running it for real, having fetched 53 voices);
and **a family which could not ask its repository, or lost some voices on the way down, leaves a failing code** —
the ask was sound and could not be done, which is the meaning this app settled on for 1 (b280). Voices which did
come down are named even when the same family goes on to refuse.

Nothing here reaches the network: families are fakes which record what they were asked.
"""

import ziomek.cli as cli_module
from ziomek.tts.engines import VoicesNotFetched


class _a_family_which_was_asked:
    """A family answering a fetch with a settled answer, recording the cache it was given."""

    def __init__(self, engine: str, fetched, names=(), held_back=None, refused=None) -> None:
        self.engine = engine
        self.fetched = fetched
        self.names = list(names)
        self.held_back = held_back
        self.refused = refused
        self.asked_with: list[str | None] = []

    def voices(self) -> list[str]:
        return list(self.names)

    def voices_still_to_fetch(self):
        return self.held_back

    def fetch_voices(self, cache_dir: None = None) -> list[str] | None:
        self.asked_with.append(cache_dir)
        if self.refused is not None:
            raise VoicesNotFetched(self.refused[0], self.refused[1])
        return self.fetched


def _the_families_asked(monkeypatch, *held):
    """Replace what families this app thinks are installed, and return what was handed to the command."""
    import ziomek.tts.engines as engines_module

    monkeypatch.setattr(engines_module, "installed_families", lambda cache_dir=None: list(held))
    return list(held)


def _asked_the_command(monkeypatch, *argv) -> int:
    """Run the command line given, with nothing else allowed to start."""

    def _never_started(*asked, **also_asked):
        raise AssertionError("a fetch was asked for, and an app was started anyway")

    monkeypatch.setattr(cli_module, "run_server", _never_started)
    monkeypatch.setattr(cli_module.sys, "argv", ["ziomek", *argv])
    return cli_module.main()


def test_the_fetch_was_understood_and_no_app_was_started(monkeypatch):
    """`--fetch-voices` is answered on its own, rather than being printed for and then serving anyway."""
    _the_families_asked(monkeypatch, _a_family_which_was_asked("kokoro", []))

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 0


def test_the_voices_brought_down_are_named_one_by_one(monkeypatch, capsys):
    """A person is told which voices are now on this machine, in the shape a voice is otherwise stated in."""
    fetched = _a_family_which_was_asked("kokoro", ["af_alice", "am_michael"])
    _the_families_asked(monkeypatch, fetched)

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 0
    stated = capsys.readouterr().out.splitlines()
    assert "kokoro: fetched 2 voices" in stated
    # The names sit indented under the count, which groups them for an eye; what is asserted is that each name
    # is stated whole and in the voice@engine shape a voice is stated in everywhere else.
    names = [line.strip() for line in stated]
    assert "af_alice@kokoro" in names
    assert "am_michael@kokoro" in names


def test_a_family_which_had_nothing_to_fetch_says_so_rather_than_saying_nothing(monkeypatch, capsys):
    """Nothing to fetch is a good answer, and is left 0."""
    _the_families_asked(monkeypatch, _a_family_which_was_asked("pocket_tts", []))

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 0
    assert "pocket_tts: nothing to fetch" in capsys.readouterr().out.splitlines()


def test_a_family_whose_voices_are_not_fetched_one_by_voice_is_said_so_and_leaves_zero(monkeypatch, capsys):
    """Voices which are rows of one bundle are a fact about the family, not a failed ask — so this says so and
    leaves 0. It was written leaving 1, and that was a real defect: on this machine the ONNX family answers this
    way every time, so the command fetched 53 voices and still left a failing code."""
    _the_families_asked(monkeypatch, _a_family_which_was_asked("kokoro_onnx", None))

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 0
    stated = capsys.readouterr().out.splitlines()
    assert any(line.startswith("kokoro_onnx:") and "not fetched one by voice" in line for line in stated)


def test_a_family_which_could_not_ask_its_repository_leaves_one(monkeypatch, capsys):
    """The ask was sound and nothing could be done about it, which is what 1 means here."""
    _the_families_asked(
        monkeypatch, _a_family_which_was_asked("kokoro", [], refused=("the repository would not answer", []))
    )

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 1
    assert "the repository would not answer" in capsys.readouterr().out


def test_voices_which_did_come_down_are_named_even_when_the_same_family_refuses(monkeypatch, capsys):
    """A fetch which lost two voices of three still reports the one it brought, rather than losing it in the
    error."""
    _the_families_asked(
        monkeypatch,
        _a_family_which_was_asked("kokoro", [], refused=("am_michael would not come down", ["af_alice"])),
    )

    assert _asked_the_command(monkeypatch, "--fetch-voices") == 1
    stated = [line.strip() for line in capsys.readouterr().out.splitlines()]
    assert "af_alice@kokoro" in stated
    # Every line this command states is led by the family it is about, refusal included, so a person reading a
    # mixed run can tell which family said what.
    assert "kokoro: am_michael would not come down" in stated


def test_the_cache_the_fetch_was_asked_about_is_carried_to_the_family(monkeypatch, tmp_path):
    """A fetch asked about a cache directory brings voices down where that cache reads them from."""
    fetched = _a_family_which_was_asked("kokoro", ["af_alice"])
    _the_families_asked(monkeypatch, fetched)

    assert _asked_the_command(monkeypatch, "--fetch-voices", "--cache-dir", str(tmp_path)) == 0
    assert fetched.asked_with == [str(tmp_path)]


def test_a_list_still_only_says_what_is_held_back_and_points_at_the_way_to_ask(monkeypatch, capsys):
    """The listing does not fetch; it states the count and now names the flag which would."""
    held = _a_family_which_was_asked("kokoro", [], names=["af_heart"], held_back=53)
    _the_families_asked(monkeypatch, held)

    assert _asked_the_command(monkeypatch, "--list-tts-voices") == 0
    shouted = capsys.readouterr()
    assert shouted.out.splitlines() == ["af_heart@kokoro"]
    assert "--fetch-voices" in shouted.err
    # The listing was asked for, so no family was asked to fetch anything.
    assert held.asked_with == []
