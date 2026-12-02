"""Whether the voice status page, with no run built, asks where the app was pointed.

`/api/tts/status` answers names from `voice_words()` when no run was built ([src/ziomek/api/tts.py:78]), and until
now passed it nothing — so a family whose names live as files under the stated cache directory contributed none of
them. Measured on this machine that is the difference between 28 names and 82.

`ziomek.server._settings` is assigned at `src/ziomek/server.py:113`, in the same startup that may not have built
`_speech` yet, and other endpoints in this very module already read it — so the page can be told where the app was
pointed at even before any weights are read. That is what these tests ask for.

The case that stays empty is a machine with no app behind it at all: with no settings there is no configured
directory to ask about, and naming what some default location happens to hold would offer voices the app may not be
pointed at.
"""

import pytest

import ziomek.api.tts as tts_api


class _a_family:
    """A family which names one voice, and remembers which cache directory it was asked about."""

    def __init__(self, seen: list[str | None], name: str) -> None:
        self.seen = seen
        self.name = name

    def voices(self) -> list[str]:
        return [self.name]


@pytest.fixture
def a_family_holding_a_name(monkeypatch):
    """A family reached through `voice_words`, with the directory it was asked about recorded."""
    import ziomek.tts.engines as engines

    seen: list[str | None] = []
    fake = _a_family(seen, "af_heart@kokoro_onnx")

    def families_there(cache_dir: str | None = None) -> list[_a_family]:
        seen.append(cache_dir)
        return [fake]

    monkeypatch.setattr(engines, "installed_families", families_there)
    return seen


class _settings:
    def __init__(self, cache_dir: str | None) -> None:
        self.cache_dir = cache_dir


def _answer_the_status_page(monkeypatch, cache_dir: str | None):
    """Ask the page the way a caller does when no run has been built.

    `what_can_be_spoken` is the answer the pages and the tools read; its no-run branch is the one which
    asked the engines about nothing.
    """
    import ziomek.server as server

    monkeypatch.setattr(server, "_speech", None)
    monkeypatch.setattr(server, "_settings", _settings(cache_dir))
    return tts_api.what_can_be_spoken()


def test_the_page_names_what_lives_where_the_app_was_pointed(monkeypatch, a_family_holding_a_name):
    answer = _answer_the_status_page(monkeypatch, "C:/weights/here")
    assert answer["voices"] == ["af_heart@kokoro_onnx"], (
        f"a name held only under the app's cache directory was not offered: {answer['voices']}"
    )
    assert a_family_holding_a_name == ["C:/weights/here"]


def test_a_page_with_no_settings_behind_it_asks_the_engines_as_it_always_did(monkeypatch, a_family_holding_a_name):
    """No settings means no configured directory, so the fallback stays the plain one."""
    answer = _answer_the_status_page(monkeypatch, None)
    assert answer["default"] == "" and answer["instances"] == []
    assert a_family_holding_a_name == [None]
