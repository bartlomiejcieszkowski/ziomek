"""Whether a roster which holds no run still asks the configured cache directory for names.

Two callers fall back to `voice_words()` when no run answers the question: `build_roster` when it is handed
no speech, and `/api/tts/status` when no run was built at all. The printed list got a cache directory of its
own once weights moved onto disk, so a name shown on the command line can be a family's; these two callers
were never given one, which means a voice drawn at random can never be one whose names live as files.

These tests ask for the directory to travel with the settings that already carry it. A status page with no
run is left out on purpose: with no run there is no configured run to take a directory from, and answering
from whatever the default location holds would name voices the app may not be pointed at.
"""

import pytest

from ziomek.config import Settings
from ziomek.roster import Roster, build_roster


class _a_family:
    """A family that names one voice, and remembers which cache directory it was asked about."""

    def __init__(self, cache_dir_seen: list[str | None], name: str) -> None:
        self.cache_dir_seen = cache_dir_seen
        self.name = name

    def voices(self) -> list[str]:
        return [self.name]


@pytest.fixture
def a_family_holding_a_name(monkeypatch):
    """A family which only speaks when it is told where to look, with its answers recorded."""
    import ziomek.tts.engines as engines

    seen: list[str | None] = []
    fake = _a_family(seen, "af_heart@kokoro_onnx")

    def families_there(cache_dir: str | None = None) -> list[_a_family]:
        seen.append(cache_dir)
        return [fake]

    monkeypatch.setattr(engines, "installed_families", families_there)
    return seen


def test_a_call_built_on_its_own_asks_the_directory_it_was_given_for_names(a_family_holding_a_name):
    roster = Roster(cache_dir="C:/weights/here")
    assert roster.voices == ["af_heart@kokoro_onnx"], (
        f"a name held only under a cache directory was not offered: {roster.voices}"
    )
    assert a_family_holding_a_name == ["C:/weights/here"]


def test_the_directory_comes_from_the_settings_the_call_was_built_from(a_family_holding_a_name):
    build_roster(Settings(cache_dir="C:/weights/there"))
    assert a_family_holding_a_name == ["C:/weights/there"], (
        "the roster was built from settings and still asked the engines about nothing"
    )


def test_a_call_built_without_a_directory_asks_the_engines_as_it_always_did(a_family_holding_a_name):
    """The fallback is not a new opinion about where weights live; without a directory it stays as it was."""
    Roster()
    assert a_family_holding_a_name == [None]
