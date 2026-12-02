"""Pytest fixtures for ziomek tests."""

import pytest


@pytest.fixture(autouse=True)
def _no_page_is_opened_by_a_test(monkeypatch):
    """A test that reaches the code which starts a browser fails here instead of opening a tab.

    Opening the roster page happens inside the app's lifespan, so a test that builds a real app and lets
    it run would open one for real. `tests/test_browser.py` patches `webbrowser.open` inside its own
    `with` blocks, which still works over this fixture.
    """
    import webbrowser

    def _refuse(url: str, *args, **kwargs) -> bool:
        raise RuntimeError(
            f"a test reached webbrowser.open({url!r}); patch webbrowser.open in that test if opening a "
            "page is what it is about"
        )

    _refuse._ziomek_guarded = True  # type: ignore[attr-defined]
    monkeypatch.setattr(webbrowser, "open", _refuse)


@pytest.fixture(autouse=True)
def _no_listener_is_woken_by_a_test(monkeypatch, request):
    """A test which does not ask for a listener gets an app that never reaches its weights.

    An app built by a test pays about five seconds of setup apiece, and the setup is a listener coming up with
    its model (measured `5.07s setup` against `0.01s call`), which prints the speech library converting weights
    to another compute type. Routes, pages and views ask nothing of that. A test which is about listening names
    `a_listener` in its signature and the guard stands aside.
    """
    if "a_listener" in request.fixturenames:
        return
    from ziomek import server

    monkeypatch.setattr(server, "stt_installed", lambda: False)


@pytest.fixture
def a_listener():
    """Ask for this in a test which is about the listener itself; the guard above stands aside for it."""
    return True


@pytest.fixture(autouse=True)
def _cleanup_stt_engine():
    """Stop STT engine after each test to prevent hanging threads."""
    yield
    try:
        from ziomek import server

        if server._stt_engine is not None:
            server._stt_engine.stop()
        # Reset so a later test cannot see an engine left behind by this one.
        server._stt_engine = None
    except Exception:
        pass


@pytest.fixture
def stt_engine_mock(mocker):
    """Mock STTEngine for listening session tests."""
    from unittest.mock import MagicMock, patch

    with patch("ziomek.mcp.listening.STTEngine") as MockEngine:
        mock_instance = MagicMock()
        mock_instance.start_recording = MagicMock()
        mock_instance.stop_recording = MagicMock()
        MockEngine.return_value = mock_instance
        yield mock_instance
