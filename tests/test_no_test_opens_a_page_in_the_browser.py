"""The suite may never start a browser.

A page that opens during `pytest` cannot be closed by the run that opened it, and it states which
test did it as if the test had meant to. Both guards here exist because starting the app is what
opens the page (`ziomek.server.create_app(..., open_browser=True)` through the lifespan in
`src/ziomek/server.py`), and a test that reaches that path without patching would open a real tab.
"""

import webbrowser

import pytest


def test_the_suite_is_guarded_against_opening_a_page():
    """Each test runs with `webbrowser.open` replaced, so a page cannot be opened for real."""
    assert getattr(webbrowser.open, "_ziomek_guarded", False) is True, (
        "webbrowser.open is the real one inside a test; the guard in tests/conftest.py is missing or was bypassed"
    )


def test_an_attempt_to_open_a_page_reports_the_test_that_asked_for_it():
    """A guard that only swallowed the call would hide which test reached it."""
    with pytest.raises(RuntimeError, match="webbrowser.open"):
        webbrowser.open("http://127.0.0.1:5004/roster")
